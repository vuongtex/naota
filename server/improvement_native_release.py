"""Inventory of an installed native release, plus launch admission against an outside review.

Hashing and listing files grants nothing. The registration a host reviews sits in a source file
of its own, kept out of the fingerprint on purpose. This module never runs a CLI, opens an
account, constructs an SDK client, spawns a process, or executes package code or a .pth file it
comes across. Covering the declared files is not an import sandbox, and it does not prove which
sections loaded first.
"""

import ast
import base64
import csv
import hashlib
import io
import json
import os
import re
import stat
import sys
import sysconfig
from email.parser import BytesParser
from pathlib import Path, PurePosixPath

_MAX_FILES = 4096
_MAX_BYTES = 64 << 20
_METADATA_CAP = 1 << 20
_RECORD_CAP = 16 << 20
_RECORD_ROWS = 32768
_WALK_ENTRIES = 65536
_SOURCE_MODULES = 16384
_TEXT_CAP = 32766
# Registration under review; the closure it vouches for never includes it.
_AUTHORITY = 'improvement_native_qualifications.py'
_AUTHORITY_MODULE = _AUTHORITY.removesuffix('.py')
# Native entry points. Local modules they import get pulled in behind them.
_SEEDS = (
    'improvement_native_release.py',
    'improvement_native_bootstrap.py',
    'improvement_fixed_worker_launch.py',
    'improvement_native_image.py',
    'improvement_native_capture.py',
    'improvement_native_capture_win32.py',
    'improvement_image_channel.py',
    'improvement_private_channel.py',
    'improvement_native_protocol.py',
    'improvement_native_sdk.py',
    'improvement_native_worker.py',
    'improvement_native_profile.py',
    'improvement_native_decisions.py',
    'improvement_native_observation.py',
    'improvement_query_dispatch.py',
    'improvement_read_outcome_broker.py',
    'improvement_read_outcome_proof.py',
)
# Directory names ignored in the source tree and in installed distributions alike.
_OMIT = frozenset(
    '__pycache__ _bundled tests test testing docs doc demos demo examples samples'.split()
)
# Pinned members of a .dist-info folder; the rest are ignored.
_METADATA = frozenset('METADATA RECORD WHEEL top_level.txt entry_points.txt'.split())
# Extras a RECORD may install outside site-packages, beside `../Scripts`.
_ANCILLARY_DIRS = tuple(
    tuple(spec.split('/'))
    for spec in (
        'share/man',
        'share/doc',
        'share/bash-completion/completions',
        'share/fish/vendor_completions.d',
        'share/zsh/site-functions',
    )
)
# Guarantees this module does not give. Every observation repeats them so none is assumed.
_COVERAGE = dict.fromkeys(
    (
        'authority',
        'unlisted_import_exclusion',
        'initial_loaded_sections',
        'dynamic_import_closure',
    ),
    'unknown',
)
_PIN_FIELDS = frozenset(
    'version provider engine_id model reasoning cli_path cli_hash cli_version sdk_version'
    ' profile_version profile_hash'.split()
)
_EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')
_LAUNCH_KINDS = ('trial', 'operation', 'preflight')
_MANIFEST_KINDS = ('guardian', 'trial', 'operation')
# Markers are evaluated as the Windows x64 host running the native path would see them.
_TARGET_MARKERS = {
    'os_name': 'nt',
    'sys_platform': 'win32',
    'platform_system': 'Windows',
    'platform_machine': 'AMD64',
}
_HEX64 = re.compile('[0-9a-f]{64}')


def _bail(reason='invalid'):
    raise ValueError(f'native_release_{reason}')


def _dumps(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False
    )


def _clone(value):
    return json.loads(_dumps(value))


def _fingerprint(content):
    return _sha256(_dumps(content).encode('utf-8'))


def _sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def _require_hex(value):
    if type(value) is not str or not _HEX64.fullmatch(value):
        _bail()


def _pin(value):
    if type(value) is not dict or any(type(field) is not str for field in value):
        _bail()
    if set(value) != _PIN_FIELDS:
        _bail()
    if type(value['version']) is not int or value['version'] != 1:
        _bail()
    for field in _PIN_FIELDS - {'version'}:
        text = value[field]
        if type(text) is not str or not text or '\x00' in text or len(text) > _TEXT_CAP:
            _bail()
    _require_hex(value['cli_hash'])
    _require_hex(value['profile_hash'])
    from improvement_native_bootstrap import _absolute

    _absolute(value['cli_path'])
    if value['provider'] != 'anthropic-cli' or value['engine_id'] != 'claude-sdk':
        _bail()
    if value['reasoning'] not in _EFFORTS:
        _bail()
    return _clone(value)


def _stamp(info):
    # Python 3.12 on Windows disagrees between stat and fstat on ctime, so ctime is only ever
    # compared across two results of one call kind, never folded into this identity.
    return (info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size)


def _guard(path):
    import improvement_blobs

    improvement_blobs.check_ancestry(path)


def _directory(path):
    folder = Path(path).absolute()
    _guard(folder)
    if not folder.is_dir():
        _bail('directory_unavailable')
    return folder


def _read(path, maximum=_MAX_BYTES):
    """A regular file's bytes; any hint that it moved while being read refuses."""
    _guard(path)
    outer = path.lstat()
    if not stat.S_ISREG(outer.st_mode) or outer.st_size > maximum:
        _bail('file_unavailable')
    with path.open('rb') as handle:
        first = os.fstat(handle.fileno())
        if _stamp(first) != _stamp(outer):
            _bail('file_changed')
        data = handle.read(maximum + 1)
        last = os.fstat(handle.fileno())
        if len(data) > maximum or _stamp(last) != _stamp(first):
            _bail('file_changed')
        if last.st_ctime_ns != first.st_ctime_ns:
            _bail('file_changed')
    _guard(path)
    again = path.lstat()
    if _stamp(again) != _stamp(outer) or again.st_ctime_ns != outer.st_ctime_ns:
        _bail('file_changed')
    return data


def _segment_bad(piece):
    return piece in ('', '.', '..') or piece[-1:] in (' ', '.')


def _checked_path(name):
    if type(name) is not str or not name or len(name) > 1000:
        _bail('path')
    if '\\' in name or ':' in name or name[0] == '/':
        _bail('path')
    if any(_segment_bad(piece) for piece in name.split('/')):
        _bail('path')
    return name


def _dotted(relative):
    suffix = '/__init__.py' if relative.endswith('/__init__.py') else '.py'
    return relative[: -len(suffix)].replace('/', '.')


def _from_target(node, package):
    """Dotted name behind a `from ... import`, relative levels resolved inside `package`."""
    if node.level == 0:
        return node.module or ''
    if node.level > len(package):
        _bail('relative_import')
    base = package[: len(package) + 1 - node.level]
    if node.module:
        base = base + [node.module]
    return '.'.join(base)


def _literal_import(node):
    """Constant argument of `__import__('x')` or `importlib.import_module('x')`, else None."""
    if not node.args or not isinstance(node.args[0], ast.Constant):
        return None
    func = node.func
    if isinstance(func, ast.Name):
        matched = func.id == '__import__'
    else:
        matched = isinstance(func, ast.Attribute) and func.attr == 'import_module'
    target = node.args[0].value
    if matched and type(target) is str and target and target[0] != '.':
        return target
    return None


def _imports(raw, relative):
    """All module names the source imports, taken from its syntax tree without running it."""
    try:
        tree = ast.parse(raw, filename=relative)
    except (SyntaxError, ValueError, RecursionError):
        _bail('source_syntax')
    *package, _leaf = relative.split('/')
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            head = _from_target(node, package)
            if head:
                names.add(head)
                names.update(head + '.' + alias.name for alias in node.names if alias.name != '*')
        elif isinstance(node, ast.Call):
            target = _literal_import(node)
            if target is not None:
                names.add(target)
    return names


def _canon_name(name):
    return re.sub('[-_.]+', '-', name).lower()


def _installed_elsewhere(name, parts):
    """True when a RECORD row puts a command or manual page outside site-packages.

    Such rows are not imports and are not followed, though RECORD still pins their bytes. Any
    other row climbing out through `..` falls through to `_checked_path`, which refuses it.
    """
    depth = 0
    while depth < len(parts) and parts[depth] == '..':
        depth += 1
    if depth == 0 or depth >= len(parts):
        return False
    rest = parts[depth:]
    if rest[0] == 'Scripts' and '..' not in rest:
        return True
    if '..' in rest or tuple(name.split('/')) != parts:
        return False
    for prefix in _ANCILLARY_DIRS:
        if len(rest) > len(prefix) and rest[: len(prefix)] == prefix:
            _checked_path('/'.join(rest))
            return True
    return False


def _record_path(name):
    """Path of a RECORD row that gets pinned and followed; None for rows that are skipped."""
    pieces = PurePosixPath(name).parts
    if pieces and pieces[0] == '..' and _installed_elsewhere(name, pieces):
        return None
    _checked_path(name)
    if any(piece in _OMIT or piece.endswith('.data') for piece in pieces):
        return None
    if name.endswith(('.pyc', '.pyo', '.exe')):
        return None
    if pieces[0].endswith('.dist-info'):
        if len(pieces) != 2 or pieces[1] not in _METADATA:
            return None
    return name


def _claim_tops(modules, relative, distribution):
    """Note the top-level import names that `relative` supplies on behalf of `distribution`."""
    segs = relative.split('/')
    if segs[0].endswith('.dist-info'):
        return
    candidates = [segs[0]]
    # pywin32 ships modules in win32/ and win32/lib/ that are imported by bare name.
    if len(segs) > 1 and segs[0] == 'win32' and (len(segs) == 2 or segs[1] == 'lib'):
        candidates.append(segs[-1])
    for candidate in candidates:
        top = candidate.split('.')[0]
        if top.isidentifier():
            modules.setdefault(top, set()).add(distribution)


def _parse_record(record, distribution, modules):
    kept = []
    folded = set()
    try:
        reader = csv.reader(io.StringIO(record.decode('utf-8')))
        for position, row in enumerate(reader):
            if position >= _RECORD_ROWS or len(row) != 3:
                _bail('record')
            listed, recorded, size = row
            path = _record_path(listed)
            if path is None:
                continue
            key = path.casefold()
            if key in folded:
                _bail('record_collision')
            folded.add(key)
            kept.append((path, recorded, size))
            _claim_tops(modules, path, distribution)
    except (UnicodeError, csv.Error):
        _bail('record')
    return kept


def _catalog(packages):
    """Distributions keyed by normalized name, and which distributions supply each module."""
    found = {}
    modules = {}
    infos = sorted(packages.glob('*.dist-info'), key=lambda entry: entry.name.casefold())
    if len(infos) > _MAX_FILES:
        _bail('distribution_limit')
    for info in infos:
        _directory(info)
        meta_bytes = _read(info / 'METADATA', _METADATA_CAP)
        meta = BytesParser().parsebytes(meta_bytes)
        if len(meta.get_all('Name', [])) != 1 or len(meta.get_all('Version', [])) != 1:
            _bail('metadata')
        name = _canon_name(meta['Name'])
        if name in found:
            _bail('distribution_collision')
        record = _read(info / 'RECORD', _RECORD_CAP)
        rows = _parse_record(record, name, modules)
        paths = {row[0] for row in rows}
        record_name = f'{info.name}/RECORD'
        if f'{info.name}/METADATA' not in paths or record_name not in paths:
            _bail('metadata_unrecorded')
        found[name] = (meta, rows, record_name, _sha256(record), _sha256(meta_bytes))
    return found, modules


def _local_modules(source):
    """Each .py under `source`, omitted folders aside, keyed by its dotted module name."""
    named = {}
    folded = set()
    entries = 0
    for folder, subdirs, files in os.walk(source, followlinks=False):
        here = Path(folder)
        _guard(here)
        entries += 1 + len(subdirs) + len(files)
        if entries > _WALK_ENTRIES:
            _bail('source_catalog_limit')
        subdirs[:] = sorted(entry for entry in subdirs if entry not in _OMIT)
        for entry in subdirs:
            _guard(here / entry)
        for file_name in sorted(files):
            if file_name[-3:] != '.py':
                continue
            relative = _checked_path((here / file_name).relative_to(source).as_posix())
            if relative == _AUTHORITY:
                continue
            if len(named) >= _SOURCE_MODULES:
                _bail('source_catalog_limit')
            if relative.casefold() in folded:
                _bail('source_collision')
            folded.add(relative.casefold())
            dotted = _dotted(relative)
            if dotted in named:
                _bail('module_collision')
            named[dotted] = relative
    return named


def _local_closure(source, seeds, named):
    """Hashes of the seeds and of every local file they reach, plus outside top-level names."""
    if type(seeds) is not tuple or not all(type(seed) is str for seed in seeds):
        _bail('seeds')
    if len(set(map(str.casefold, seeds))) != len(seeds):
        _bail('source_collision')
    pending = set(seeds)
    pending.discard(_AUTHORITY)
    digests = {}
    outside = set()
    while pending:
        relative = min(pending)
        pending.remove(relative)
        _checked_path(relative)
        if relative in digests:
            continue
        body = _read(source / relative)
        digests[relative] = _sha256(body)
        if len(digests) > _MAX_FILES:
            _bail('file_limit')
        for imported in _imports(body, relative):
            pieces = imported.split('.')
            top = pieces[0]
            if top == _AUTHORITY_MODULE:
                continue
            hits = []
            for end in range(1, len(pieces) + 1):
                prefix = '.'.join(pieces[:end])
                if prefix in named:
                    hits.append(named[prefix])
            if hits:
                pending.update(hits)
            elif top not in sys.stdlib_module_names and top not in sys.builtin_module_names:
                outside.add(top)
    return digests, outside


def _dependency_closure(catalog, modules, outside):
    """Each needed distribution with its requested extras, walking Requires-Dist for Windows."""
    pending = {'claude-agent-sdk': set(), 'pywin32': set()}
    for module in outside:
        if module not in modules:
            _bail('dependency_missing')
        for owner in modules[module]:
            pending.setdefault(owner, set())
    from packaging.markers import default_environment
    from packaging.requirements import InvalidRequirement, Requirement

    env = {**default_environment(), **_TARGET_MARKERS}
    picked = {}
    while pending:
        name = min(pending)
        wanted = pending.pop(name)
        if name not in catalog:
            _bail('dependency_missing')
        prior = picked.get(name)
        if prior is not None and wanted <= prior:
            continue
        extras = wanted if prior is None else wanted | prior
        picked[name] = extras
        for spec in catalog[name][0].get_all('Requires-Dist', []):
            try:
                requirement = Requirement(spec)
            except InvalidRequirement:
                _bail('requirement')
            if requirement.url is not None:
                _bail('requirement_url')
            marker = requirement.marker
            if marker and not any(
                marker.evaluate({**env, 'extra': extra}) for extra in {''} | extras
            ):
                continue
            needed = _canon_name(requirement.name)
            if needed not in catalog:
                _bail('dependency_missing')
            version = catalog[needed][0]['Version']
            specifier = requirement.specifier
            if specifier and not specifier.contains(version, prereleases=True):
                _bail('dependency_version')
            pending.setdefault(needed, set()).update(requirement.extras)
    return picked


def _record_digest(hexdigest):
    """sha256 as RECORD writes it: urlsafe base64 with the padding dropped."""
    packed = base64.urlsafe_b64encode(bytes.fromhex(hexdigest)).decode('ascii')
    return 'sha256=' + packed.rstrip('=')


def _pin_installed(packages, catalog, picked, source_count):
    """Hash each pinned file of the picked distributions and hold it to its RECORD row."""
    hashes = {}
    folded = set()
    for name in sorted(picked):
        _meta, rows, record_name, record_hash, meta_hash = catalog[name]
        meta_name = record_name.rpartition('/')[0] + '/METADATA'
        for relative, expected, size in rows:
            if relative.casefold() in folded:
                _bail('import_collision')
            if source_count + len(hashes) >= _MAX_FILES:
                _bail('file_limit')
            data = _read(packages.joinpath(*relative.split('/')))
            digest = _sha256(data)
            if relative == meta_name and digest != meta_hash:
                _bail('metadata_changed')
            if relative != record_name:
                if expected != _record_digest(digest) or size != str(len(data)):
                    _bail('installed_file_changed')
            else:
                # RECORD has no hash of itself; the catalog hashed it on first read.
                if expected or size:
                    _bail('record_self_hash')
                if digest != record_hash:
                    _bail('record_changed')
            hashes[relative] = digest
            folded.add(relative.casefold())
    return hashes


def _inventory(source, packages, seeds, *, sdk_version=None):
    """Private inventory step. A fixture that calls it gets no launch authority from it."""
    source = _directory(source)
    packages = _directory(packages)
    named = _local_modules(source)
    sources, outside = _local_closure(source, seeds, named)
    catalog, owners = _catalog(packages)
    if sdk_version is not None:
        sdk = catalog.get('claude-agent-sdk')
        if sdk is None or sdk[0]['Version'] != sdk_version:
            _bail('sdk_changed')
    picked = _dependency_closure(catalog, owners, outside)
    installed = _pin_installed(packages, catalog, picked, len(sources))
    return dict(sorted(sources.items())), dict(sorted(installed.items()))


def _runtime_pins():
    if os.name != 'nt':
        raise OSError('native_release_windows_required')
    import msvcrt

    from improvement_native_bootstrap import _runtime_paths, _same_path
    from improvement_native_image import ImageReadGuard

    located = _runtime_paths()
    base = getattr(sys, '_base_executable', sys.executable)
    if not _same_path(located['executable'], base):
        _bail('base_executable_mismatch')
    pins = {}
    for name, value in located.items():
        path = Path(value)
        digest = _sha256(_read(path))
        with ImageReadGuard(path, digest) as guard, path.open('rb') as handle:
            result = guard.compare_file_handle(msvcrt.get_osfhandle(handle.fileno()))
            if result['matches'] is not True:
                _bail('runtime_changed')
            seen = result['actual']
            pins[name] = {'path': str(path)}
            for field in ('sha256', 'volume_serial_64', 'file_id_128'):
                pins[name][field] = seen[field]
    if set(pins) != {'executable', 'dll'}:
        _bail('runtime')
    return pins


def observe_release(pin, *, source_root=None, site_packages=None):
    """Read one candidate release. Other roots only change what gets observed."""
    checked = _pin(pin)
    from improvement_native_bootstrap import validate_bootstrap_manifest
    from improvement_claude import PROFILE_SOURCES

    root = Path(__file__).parent if source_root is None else source_root
    source = _directory(root)
    purelib = sysconfig.get_path('purelib') if site_packages is None else site_packages
    packages = _directory(purelib)
    seeds = tuple(sorted(set(PROFILE_SOURCES).union(_SEEDS).difference({_AUTHORITY})))
    sources, imports = _inventory(source, packages, seeds, sdk_version=checked['sdk_version'])
    profile = {name: sources[name] for name in PROFILE_SOURCES if name != _AUTHORITY}
    if _fingerprint(profile) != checked['profile_hash']:
        _bail('profile_changed')
    runtime = _runtime_pins()
    content = {
        'version': 1,
        'runtime': {name: entry['sha256'] for name, entry in runtime.items()},
        'source': sources,
        'imports': imports,
    }
    manifests = {
        kind: validate_bootstrap_manifest(
            {
                'version': 1,
                'entrypoint': kind,
                'runtime': runtime,
                'source': {'files': sources, 'root': str(source)},
                'imports': {'files': imports, 'site_packages': str(packages)},
            }
        )
        for kind in _MANIFEST_KINDS
    }
    return _clone(
        {
            'version': 1,
            'fingerprint': _fingerprint(content),
            'content': content,
            'manifests': manifests,
            'coverage': _COVERAGE,
        }
    )


def qualified_launch(pin, *, kind, scratch):
    """Admit a launch only if an outside reviewed registration matches these exact pins."""
    pin = _pin(pin)
    from improvement_fixed_worker_launch import _policy
    from improvement_native_bootstrap import _absolute
    from improvement_native_qualifications import REVIEWED_RELEASES

    if type(kind) is not str or kind not in _LAUNCH_KINDS:
        _bail()
    _absolute(scratch)
    prefix = (sys.platform,) + tuple(
        pin[field]
        for field in ('cli_version', 'cli_hash', 'sdk_version', 'profile_version', 'profile_hash')
    )
    matches = {
        key: value
        for key, value in REVIEWED_RELEASES.items()
        if type(key) is tuple and len(key) == 7 and key[:6] == prefix
    }
    if not matches:
        raise PermissionError('native_release_unqualified')
    for key, value in matches.items():
        _require_hex(key[-1])
        _require_hex(value)
    observed = observe_release(pin)
    qualification = matches.get(prefix + (observed['fingerprint'],))
    if qualification is None:
        raise PermissionError('native_release_unqualified')
    manifests = observed['manifests']
    bootstrap = manifests['trial' if kind == 'preflight' else kind]
    return _clone(
        {
            'guardian_manifest': manifests['guardian'],
            'policy': _policy({'version': 1, 'bootstrap': bootstrap, 'scratch': scratch}),
            'image_policy': {'version': 1, 'path': pin['cli_path'], 'sha256': pin['cli_hash']},
            'release_fingerprint': observed['fingerprint'],
            'qualification_hash': qualification,
        }
    )
