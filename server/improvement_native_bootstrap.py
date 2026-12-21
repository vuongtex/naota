"""The fixed entry point the Windows improvement worker starts from.

Verifying the declared files is not an import sandbox. Before any launch the host must itself
authenticate these bootstrap bytes along with the whole qualified manifest (source, runtime and
import files). A file that hashes itself proves nothing, and neither the path of a loaded module
nor today's bytes on disk say anything about the sections mapped when the process began.
Merely importing this module touches no SDK, account, model input or business code.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import sys
import types
from pathlib import Path, PureWindowsPath

_SELF_FILE = 'improvement_native_bootstrap.py'
_IMAGE_FILE = 'improvement_native_image.py'
_ENTRY_FILES = {
    'trial': 'improvement_worker.py',
    'operation': 'improvement_operation_worker.py',
    'guardian': 'improvement_native_lifetime.py',
}
_FRAME_LIMIT = 1 << 20
_FILE_LIMIT = 4096
_SOURCE_LIMIT = 8 << 20
_WIN_PATH_UNITS = 32766
_HEX64 = re.compile(r'[0-9a-f]{64}')
_HEX32 = re.compile(r'[0-9a-f]{32}')
_DRIVE = re.compile(r'[A-Za-z]:')
_BAD_TAIL = (' ', '.')
_PIN_KEYS = {'path', 'sha256', 'volume_serial_64', 'file_id_128'}
_IDENTITY_KEYS = ('sha256', 'volume_serial_64', 'file_id_128')
_MANIFEST_KEYS = {'version', 'entrypoint', 'runtime', 'source', 'imports'}
_HEADER = struct.Struct('>I')
_LIMITS_UNPROVEN = {
    'declared_pins': 'verified',
    'unlisted_import_exclusion': 'unknown',
    'initial_loaded_sections': 'unknown',
    'host_manifest_authentication': 'external_required',
}
# Owners whose cleanup failed are parked here so their handles stay alive for another attempt.
_kept_owners = []


def _refuse():
    raise ValueError('invalid_native_bootstrap')


def _require(condition):
    if not condition:
        _refuse()


def _utf16_units(text):
    """Length of `text` as UTF-16 code units, or None when it holds a lone surrogate."""
    units = 0
    for char in text:
        point = ord(char)
        if 0xD800 <= point <= 0xDFFF:
            return None
        units += 2 if point > 0xFFFF else 1
    return units


def _check_text(value):
    """Require a non-empty str, free of NUL, short enough for a Windows wide-string path."""
    _require(type(value) is str and value and '\x00' not in value)
    units = _utf16_units(value)
    _require(units is not None and units <= _WIN_PATH_UNITS)


def _check_sha256(value):
    _require(type(value) is str and _HEX64.fullmatch(value) is not None)


def _check_keys(value, fields):
    _require(type(value) is dict)
    only_text_keys = all(type(key) is str for key in value)
    _require(only_text_keys and set(value) == fields)


def _dotted(part):
    """True for '.', '..' and names Windows would quietly trim (ending in a space or a dot)."""
    return part in ('.', '..') or part.endswith(_BAD_TAIL)


def _absolute(path_text):
    _check_text(path_text)
    windows_path = PureWindowsPath(path_text)
    _require(windows_path.is_absolute() and _DRIVE.fullmatch(windows_path.drive) is not None)
    below_drive = path_text.replace('\\', '/').split('/')[1:]
    _require(all(not _dotted(part) for part in below_drive))


def _relative_name_ok(name):
    if len(name) > 1000 or name.startswith('/') or '\\' in name or ':' in name:
        return False
    return all(part and not _dotted(part) for part in name.split('/'))


def _check_file_map(value):
    """Require a {relative posix name: sha256} map with no names equal up to case."""
    _require(type(value) is dict and len(value) <= _FILE_LIMIT)
    folded_names = set()
    for name in value:
        _check_text(name)
        folded = name.casefold()
        _require(_relative_name_ok(name) and folded not in folded_names)
        folded_names.add(folded)
        _check_sha256(value[name])


def _canonical(document):
    return json.dumps(
        document, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False
    ).encode('utf-8')


def _check_runtime_pin(pin):
    _check_keys(pin, _PIN_KEYS)
    _absolute(pin['path'])
    _check_sha256(pin['sha256'])
    volume = pin['volume_serial_64']
    _require(type(volume) is int and 0 < volume < 2**64)
    identity = pin['file_id_128']
    _require(type(identity) is str and _HEX32.fullmatch(identity) is not None)


def validate_bootstrap_manifest(manifest):
    """Verify every declared pin and return an independent deep copy of the manifest.

    Qualifying and authenticating the manifest stays the host's responsibility.
    """
    _check_keys(manifest, _MANIFEST_KEYS)
    entrypoint = manifest['entrypoint']
    _require(type(manifest['version']) is int and manifest['version'] == 1)
    _require(type(entrypoint) is str and entrypoint in _ENTRY_FILES)
    _check_keys(manifest['runtime'], {'executable', 'dll'})
    for runtime_pin in manifest['runtime'].values():
        _check_runtime_pin(runtime_pin)
    source, imports = manifest['source'], manifest['imports']
    _check_keys(source, {'root', 'files'})
    _check_keys(imports, {'site_packages', 'files'})
    _absolute(source['root'])
    _absolute(imports['site_packages'])
    _check_file_map(source['files'])
    _check_file_map(imports['files'])
    _require({_SELF_FILE, _IMAGE_FILE, _ENTRY_FILES[entrypoint]}.issubset(source['files']))
    _require(len(source['files']) + len(imports['files']) <= _FILE_LIMIT)
    frame_body = _canonical(manifest)
    _require(len(frame_body) <= _FRAME_LIMIT)
    return json.loads(frame_body)


def encode_bootstrap_frame(manifest) -> bytes:
    """The canonical manifest, prefixed by its byte length as a big-endian 32-bit unsigned."""
    frame_body = _canonical(validate_bootstrap_manifest(manifest))
    return _HEADER.pack(len(frame_body)) + frame_body


def _read_exactly(fd, count):
    """Read precisely `count` bytes with os.read so nothing beyond this frame is consumed."""
    received = bytearray()
    while len(received) < count:
        chunk = os.read(fd, count - len(received))
        if not chunk:
            raise ValueError('native_bootstrap_frame_incomplete')
        received.extend(chunk)
    return bytes(received)


def _unique_keys(pairs):
    """JSON object hook that rejects an object naming the same key twice."""
    unique = {}
    for key, member in pairs:
        _require(key not in unique)
        unique[key] = member
    return unique


def _no_constants(_name):
    """JSON constant hook: NaN and the infinities are never acceptable."""
    _refuse()


def read_bootstrap_frame(fd=0):
    """Consume one frame from `fd`, leaving the worker packet behind it unread."""
    _require(type(fd) is int and fd >= 0)
    (size,) = _HEADER.unpack(_read_exactly(fd, _HEADER.size))
    _require(0 < size <= _FRAME_LIMIT)
    try:
        decoded = json.loads(
            _read_exactly(fd, size), object_pairs_hook=_unique_keys, parse_constant=_no_constants
        )
        return validate_bootstrap_manifest(decoded)
    except (UnicodeError, ValueError, RecursionError):
        raise ValueError('invalid_native_bootstrap') from None


def _require_isolated():
    isolated = sys.flags.isolated == 1 and sys.flags.no_site == 1
    if isolated and sys.dont_write_bytecode and 'site' not in sys.modules:
        return
    raise ValueError('native_bootstrap_isolation_required')


def _runtime_paths():
    """Actual paths of the running executable and Python DLL, asked of Win32 in this process."""
    if os.name != 'nt':
        raise OSError('native_bootstrap_windows_required')
    import ctypes
    from ctypes import wintypes

    dll_handle = getattr(sys, 'dllhandle', None)
    if type(dll_handle) is not int or dll_handle <= 0:
        raise ValueError('native_bootstrap_python_dll_unavailable')
    get_name = ctypes.WinDLL('kernel32', use_last_error=True).GetModuleFileNameW
    get_name.argtypes = [wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
    get_name.restype = wintypes.DWORD
    paths = {}
    for label, handle in (('executable', None), ('dll', dll_handle)):
        wide = ctypes.create_unicode_buffer(32768)
        length = get_name(handle, wide, len(wide))
        if not 0 < length < len(wide):
            raise OSError('native_bootstrap_module_path_unavailable')
        paths[label] = wide.value
    return paths


def _normalized_path(item):
    return os.path.normcase(os.path.normpath(str(item)))


def _same_path(first, second):
    return _normalized_path(first) == _normalized_path(second)


def _verified_bytes(path, digest):
    """Bytes of `path`, refused if empty, over the size cap or not hashing to `digest`."""
    with open(path, 'rb') as stream:
        data = stream.read(_SOURCE_LIMIT + 1)
    if not 0 < len(data) <= _SOURCE_LIMIT or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('native_bootstrap_source_changed')
    return data


def _load_guard_type(source_root, digests):
    """Run the verified image module in a clean namespace and hand back its guard class."""
    location = source_root / _IMAGE_FILE
    image_source = _verified_bytes(location, digests[_IMAGE_FILE])
    namespace = types.ModuleType('_naota_verified_bootstrap_image')
    namespace.__file__ = str(location)
    exec(compile(image_source, str(location), 'exec'), namespace.__dict__)
    return namespace.ImageReadGuard


def _keep_for_retry(stuck, failure):
    if not any(kept is stuck for kept in _kept_owners):
        _kept_owners.append(stuck)
    failure.owner = stuck


class BootstrapOwner:
    """Owns the declared-file guards, the DLL search entry and the verified fixed target.

    prepare, run_target and close run synchronously inside a single isolated Windows worker,
    and the manifest is copied when the owner is built. Files are checked only through the
    public ImageReadGuard methods, never through a private handle. snapshot() says outright that
    excluding unlisted imports, the initially loaded sections and host authentication are NOT
    proven. If close fails, the leftover resources, the owner and error.owner stay for a retry.
    """

    def __init__(self, manifest):
        # Validation also leaves this owner with a private deep copy.
        self._manifest = validate_bootstrap_manifest(manifest)
        self._resources = []
        self._guards = []
        self._path_before = None
        self._target_path = None
        self._target_bytes = None
        self._prepared = self._closing = self._closed = False
        self._target_started = False

    def _usable(self):
        return self._prepared and not self._closing and not self._closed

    def _add_guard(self, kind, path, digest):
        try:
            created = kind(path, digest)
        except BaseException as exc:
            # A guard that broke halfway can still own a handle, which close() has to release.
            half_built = getattr(exc, 'guard', None)
            if half_built is not None:
                self._resources.append(half_built)
            raise
        self._resources.append(created)
        self._guards.append(created)
        return created

    def _check_runtime(self, runtime):
        observed = _runtime_paths()
        wanted_exe = runtime['executable']['path']
        launcher = getattr(sys, '_base_executable', sys.executable)
        exe_matches = _same_path(sys.executable, wanted_exe) and _same_path(launcher, wanted_exe)
        modules_match = all(
            _same_path(observed[label], pin['path']) for label, pin in runtime.items()
        )
        if not (exe_matches and modules_match):
            raise ValueError('native_bootstrap_runtime_path_mismatch')

    def _pin_runtime_files(self, guard_type, runtime):
        import msvcrt

        for runtime_pin in runtime.values():
            guard = self._add_guard(guard_type, Path(runtime_pin['path']), runtime_pin['sha256'])
            opened = open(runtime_pin['path'], 'rb')
            self._resources.append(opened)
            result = guard.compare_file_handle(msvcrt.get_osfhandle(opened.fileno()))
            seen = result['actual']
            identical = result['matches'] is True and all(
                seen[key] == runtime_pin[key] for key in _IDENTITY_KEYS
            )
            if not identical:
                raise ValueError('native_bootstrap_runtime_identity_mismatch')

    def _guard_tree(self, guard_type, base, listing):
        for relative, digest in listing.items():
            self._add_guard(guard_type, base.joinpath(*relative.split('/')), digest)

    def _set_import_path(self, root, packages):
        win32 = packages / 'win32'
        leading = [root, packages, win32, win32 / 'lib']
        dll_folder = packages / 'pywin32_system32'
        if any(not folder.is_dir() for folder in (*leading, dll_folder)):
            raise ValueError('native_bootstrap_import_directory_unavailable')
        self._resources.append(os.add_dll_directory(str(dll_folder)))
        self._path_before = sys.path.copy()
        leading_text = [str(folder) for folder in leading]
        remainder = [
            entry
            for entry in sys.path
            if not any(_same_path(entry, front) for front in leading_text)
        ]
        sys.path[:] = leading_text + remainder

    def _prepare_steps(self):
        _require_isolated()
        manifest = self._manifest
        self._check_runtime(manifest['runtime'])
        this_file = Path(__file__)
        root = this_file.resolve().parent
        if this_file.name != _SELF_FILE or not _same_path(root, manifest['source']['root']):
            raise ValueError('native_bootstrap_source_root_mismatch')
        declared = manifest['source']['files']
        guard_type = _load_guard_type(root, declared)
        self._pin_runtime_files(guard_type, manifest['runtime'])
        self._guard_tree(guard_type, root, declared)
        site_packages = Path(manifest['imports']['site_packages'])
        self._guard_tree(guard_type, site_packages, manifest['imports']['files'])
        target = root / _ENTRY_FILES[manifest['entrypoint']]
        self._target_path = target
        self._target_bytes = _verified_bytes(target, declared[target.name])
        self._set_import_path(root, site_packages)

    def prepare(self):
        if any((self._prepared, self._closing, self._closed)):
            raise ValueError('native_bootstrap_owner_unavailable')
        if os.name != 'nt':
            raise OSError('native_bootstrap_windows_required')
        try:
            self._prepare_steps()
            self._prepared = True
            return self.snapshot()
        except BaseException as failure:
            self._close_after(failure)
            raise

    def _close_after(self, error):
        """Tidy up after prepare failed; a failing cleanup is raised with `error` as its cause."""
        try:
            self.close()
        except BaseException as cleanup_failure:
            raise cleanup_failure from error

    def snapshot(self):
        if not self._usable():
            raise ValueError('native_bootstrap_owner_unavailable')
        for checker in self._guards:
            checker.snapshot()
        return {
            'version': 1,
            'entrypoint': self._manifest['entrypoint'],
            'manifest_hash': hashlib.sha256(_canonical(self._manifest)).hexdigest(),
            'declared_files': len(self._guards),
            'site_processing': False,
            'coverage': dict(_LIMITS_UNPROVEN),
        }

    def run_target(self):
        self.snapshot()
        if self._target_started:
            raise ValueError('native_bootstrap_target_already_run')
        self._target_started = True
        script = str(self._target_path)
        saved_argv = list(sys.argv)
        sys.argv[:] = [script]
        namespace = {'__name__': '__main__', '__file__': script}
        for dunder in ('__package__', '__spec__', '__cached__', '__loader__'):
            namespace[dunder] = None
        try:
            exec(compile(self._target_bytes, script, 'exec'), namespace)
        except SystemExit as exit_request:
            status = exit_request.code
            if status is None:
                return 0
            return status if type(status) is int else 1
        finally:
            sys.argv[:] = saved_argv
        return 0

    def _release_resources(self):
        # Close newest first. A resource leaves the list only after it closed, so a retry
        # continues exactly where the failure stopped.
        open_items = self._resources
        while open_items:
            open_items[-1].close()
            del open_items[-1]

    def close(self):
        self._closing = True
        try:
            self._release_resources()
        except BaseException as failure:
            _keep_for_retry(self, failure)
            raise
        previous_path, self._path_before = self._path_before, None
        if previous_path is not None:
            sys.path[:] = previous_path
        self._closed = True
        _kept_owners[:] = [kept for kept in _kept_owners if kept is not self]


def _close_keeping(holder, cause=None):
    """Close `holder`; on failure keep it referenced and chain the error to `cause` if given."""
    try:
        holder.close()
    except BaseException as failure:
        _keep_for_retry(holder, failure)
        if cause is not None:
            raise failure from cause
        raise


def bootstrap_main():
    """Read one pin frame, run the single fixed target and keep any owner that failed cleanup."""
    if len(sys.argv) != 1:
        raise ValueError('native_bootstrap_arguments_forbidden')
    pinned = read_bootstrap_frame()
    runner = BootstrapOwner(pinned)
    try:
        runner.prepare()
        status = runner.run_target()
    except BaseException as problem:
        _close_keeping(runner, problem)
        raise
    _close_keeping(runner)
    return status


if __name__ == '__main__':
    raise SystemExit(bootstrap_main())
