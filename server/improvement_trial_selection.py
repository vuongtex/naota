"""Capture the model choice a trial will use, by reading files only.

Nothing here decrypts the config or starts a runtime. The normal Claude factory falls back to
SDK defaults for model and provider; a trial may not, so a missing persisted choice is an error.
Runtime versions are looked up in the verified hash allowlist instead of asking the CLI.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.metadata
import inspect
import json
import math
import os
import re
import shutil
import stat
import sys
import threading
import types
from functools import wraps
from pathlib import Path

import improvement_claude as native

MAX_SETTINGS_BYTES = 1024 * 1024
MAX_BINARY_BYTES = 512 * 1024 * 1024
_SELECTION_KEYS = frozenset(('provider', 'model', 'reasoning', 'auth_mode', 'fast'))
_TEXT_KEYS = ('provider', 'model', 'reasoning', 'auth_mode')
_AUTH_MODES = ('subscription', 'api_key')
_TRIAL_REASONING = ('low', 'medium', 'high', 'xhigh', 'max')
_CHUNK = 1 << 20
_REPARSE_POINT = 0x400
# Per thread: while a bounded observation runs, maps each CLI path to (limit, digest result).
_observation_state = threading.local()

# AST digests of the discovery helpers whose behaviour was reviewed. When one of them changes,
# review parity again and update the digest, so the SDK never quietly gets another executable.
# The digests use the Python 3.12 form of ast.dump (empty fields listed); see _canonical_dump.
_DISCOVERY_CODE = {
    'tim_binary': '297bce2c887b4933842b7b138e891ae08f1f125cbfc9fa2300081cce12f31352',
    '_duong_dan_tim_binary': '778dc4145d08aeeba99756272b1d2bd2b075bef9bf08d18d5060ee925f3eefd0',
    '_thu_muc_bin_windows': 'c23857a86eb56fd1d42bcb157f45bca1b60184a6862791e6d567ad10716387cd',
    '_home_dir': 'd4b53ee2abf82349eed8bd8eda2f60328178c685f126844e46e2c1d681fb3ab8',
    '_state_dir': '23997eeab90ff9f506032190fb3fbd3b6a3938a1861dae45b281a5c233b587d4',
    '_doc_bin_nho': '33539bd5e7c467dda26fc8da54986d4aec16894beb530ee3df7601b20d400245',
    '_binary_da_nho': 'c2ba89cf3a0ba44fa601bbff4c26568c2af56296d022402bdefd7d8ed03c85f2',
    'ClaudeSDK._options': 'ca83718d337af08928b912d7e7ac690d0b512c0cf2f907fa0614e1def7d966f4',
}


def _error(reason):
    """Every refusal of this module is a ValueError whose code starts with trial_selection_."""
    return ValueError(f'trial_selection_{reason}')


# Strict JSON: a repeated key or a NaN/Infinity literal makes the whole document invalid.


def _unique_object(items):
    built = {}
    for name, member in items:
        if name in built:
            raise _error('duplicate_key')
        built[name] = member
    return built


def _finite_float(literal):
    number = float(literal)
    if math.isfinite(number):
        return number
    raise _error('nonfinite_json')


def _reject_constant(literal):
    raise _error('nonfinite_json')


def _strict_json(payload):
    return json.loads(
        payload.decode('utf-8'),
        object_pairs_hook=_unique_object,
        parse_constant=_reject_constant,
        parse_float=_finite_float,
    )


# File identity and reads that refuse links, swaps and growth while the bytes are taken.


def _identity(stat_result):
    # On Windows with Python 3.12, lstat reports creation time in ctime but fstat reports the
    # change time, so st_birthtime_ns is the field both agree on. lstat also derives exec bits
    # from a .exe name and fstat does not, which is why the mode is reduced to the file kind.
    created = getattr(stat_result, 'st_birthtime_ns', stat_result.st_ctime_ns)
    attributes = getattr(stat_result, 'st_file_attributes', 0)
    kind = stat.S_IFMT(stat_result.st_mode)
    return (
        stat_result.st_dev,
        stat_result.st_ino,
        kind,
        stat_result.st_size,
        stat_result.st_mtime_ns,
        created,
        attributes,
    )


def _regular_file_info(location):
    newest = None
    # Walk from the root down so a linked ancestor is caught before the leaf is trusted.
    for step in reversed((location, *location.parents)):
        newest = step.lstat()
        linked = stat.S_ISLNK(newest.st_mode)
        if linked or getattr(newest, 'st_file_attributes', 0) & _REPARSE_POINT:
            raise _error('linked_source')
    if newest is None or not stat.S_ISREG(newest.st_mode):
        raise _error('nonregular_source')
    return newest


def _open_readonly(location):
    mode = os.O_RDONLY
    for optional in ('O_BINARY', 'O_NOFOLLOW', 'O_NONBLOCK'):
        mode |= getattr(os, optional, 0)
    return os.open(location, mode)


def _within_limit(info, limit):
    if not 0 <= info.st_size <= limit:
        raise _error('source_size')


def _read_stable(path, limit, *, digest=False):
    """Read a regular file whose identity must match before, during and after the read."""
    try:
        location = Path(path).absolute()
        opened_as = _regular_file_info(location)
        _within_limit(opened_as, limit)
        with os.fdopen(_open_readonly(location), 'rb') as stream:
            if _identity(os.fstat(stream.fileno())) != _identity(opened_as):
                raise _error('source_changed')
            sink = hashlib.sha256() if digest else bytearray()
            append = sink.update if digest else sink.extend
            consumed = 0
            while chunk := stream.read(min(_CHUNK, limit - consumed + 1)):
                consumed += len(chunk)
                if consumed > limit:
                    raise _error('source_size')
                append(chunk)
            finished = os.fstat(stream.fileno())
            intact = _identity(finished) == _identity(opened_as) and consumed == opened_as.st_size
            if not intact or _identity(_regular_file_info(location)) != _identity(opened_as):
                raise _error('source_changed')
        payload = sink.hexdigest() if digest else bytes(sink)
        return payload, _identity(opened_as)
    except (OSError, TypeError, OverflowError):
        raise _error('source_unavailable') from None


def _bounded_binary_reads(check):
    """Let one synchronous view check hash each CLI binary once, then hash it again at the end.

    Repeated observations inside the call still reopen the file and compare identity. Nothing
    is returned until every binary seen has been read in full once more. Do not wrap writers,
    async code or anything that runs the native CLI or a model.
    """
    unsupported = (
        inspect.iscoroutinefunction(check)
        or inspect.isgeneratorfunction(check)
        or inspect.isasyncgenfunction(check)
    )
    if unsupported:
        raise TypeError('trial_selection_observation_requires_sync')

    @wraps(check)
    def guarded(*call_args, **call_kwargs):
        if getattr(_observation_state, 'values', None) is not None:
            raise _error('observation_nested')
        recorded = {}
        _observation_state.values = recorded
        try:
            outcome = check(*call_args, **call_kwargs)
            # Stop serving cached digests first; the final pass must read real bytes.
            _observation_state.values = None
            for location, (limit, earlier) in recorded.items():
                if _read_stable(location, limit, digest=True) != earlier:
                    raise _error('source_changed')
            return outcome
        finally:
            _observation_state.values = None

    return guarded


def _read_binary(path, limit):
    """Digest a CLI binary; only inside _bounded_binary_reads may a digest be reused."""
    recorded = getattr(_observation_state, 'values', None)
    if recorded is None:
        return _read_stable(path, limit, digest=True)
    try:
        location = Path(path).absolute()
        entry = recorded.get(location)
        if entry is None:
            fresh = _read_stable(location, limit, digest=True)
            recorded[location] = (limit, fresh)
            return fresh
        earlier = entry[1]
        expected = earlier[1]
        current = _regular_file_info(location)
        _within_limit(current, limit)
        if _identity(current) != expected:
            raise _error('source_changed')
        handle_fd = _open_readonly(location)
        try:
            same = (
                _identity(os.fstat(handle_fd)) == expected
                and _identity(_regular_file_info(location)) == expected
                and _identity(os.fstat(handle_fd)) == expected
            )
            if not same:
                raise _error('source_changed')
        finally:
            os.close(handle_fd)
        return earlier
    except (OSError, TypeError, OverflowError):
        raise _error('source_unavailable') from None


# Audit of the ordinary discovery code, checked against source without running it.


def _nested_code_objects(top):
    yield top
    for const in top.co_consts:
        if type(const) is types.CodeType:
            yield from _nested_code_objects(const)


def _child_definition(body, wanted):
    for item in body:
        if isinstance(item, (ast.ClassDef, ast.FunctionDef)) and item.name == wanted:
            return item
    raise _error('discovery_changed')


def _canonical_dump(node):
    # Python 3.13 started leaving empty lists and None out of ast.dump unless show_empty is set,
    # which changed every digest. Asking for them keeps one form from 3.12 onwards.
    if sys.version_info >= (3, 13):
        return ast.dump(node, include_attributes=False, show_empty=True)
    return ast.dump(node, include_attributes=False)


def _audited(function, node, module, module_name, source_path, dotted):
    if type(function) is not types.FunctionType:
        return False
    if function.__globals__ is not module.__dict__ or function.__closure__:
        return False
    defined_in = Path(function.__code__.co_filename).resolve()
    if function.__module__ != module_name or defined_in != source_path:
        return False
    dumped = _canonical_dump(node).encode()
    return hashlib.sha256(dumped).hexdigest() == _DISCOVERY_CODE[dotted]


def _verify_discovery_module(module, module_name, qualified_names):
    """Confirm each loaded function is the audited one from the file on disk; run nothing."""
    source_path = Path(__file__).resolve().parent / f'{module_name}.py'
    loaded = (
        type(module) is types.ModuleType
        and sys.modules.get(module_name) is module
        and Path(module.__file__).resolve() == source_path
    )
    if not loaded:
        raise _error('discovery_changed')
    source_bytes = _read_stable(source_path, 8 * MAX_SETTINGS_BYTES)[0]
    syntax = ast.parse(source_bytes)
    code_objects = None
    for qualified in qualified_names:
        target, body = module, syntax.body
        for segment in qualified.split('.'):
            target = getattr(target, segment, None)
            node = _child_definition(body, segment)
            body = node.body
        if not _audited(target, node, module, module_name, source_path, qualified):
            raise _error('discovery_changed')
        if code_objects is None:
            filename = target.__code__.co_filename
            compiled = compile(source_bytes, filename, 'exec', dont_inherit=True)
            code_objects = list(_nested_code_objects(compiled))
        if target.__code__ not in code_objects:
            raise _error('discovery_changed')
    return syntax


def _module_assignments(syntax):
    found = {}
    for statement in syntax.body:
        if isinstance(statement, ast.Assign):
            for name_node in statement.targets:
                if isinstance(name_node, ast.Name):
                    found[name_node.id] = statement.value
    return found


def _discovery_guard(cli, sdk, state_root):
    top_level = [key for key in _DISCOVERY_CODE if '.' not in key]
    syntax = _verify_discovery_module(cli, 'claude_cli', top_level)
    _verify_discovery_module(sdk, 'claude_sdk_engine', ['ClaudeSDK._options'])
    expected_modules = (
        ('os', os),
        ('sys', sys),
        ('shutil', shutil),
        ('Path', Path),
        ('re', re),
        ('json', json),
    )
    for attr, module in expected_modules:
        if getattr(cli, attr, None) is not module:
            raise _error('discovery_changed')
    sdk_ready = (
        sdk.os is os and sdk._SDK_OK is True and sdk._sdk is sys.modules.get('claude_agent_sdk')
    )
    if not sdk_ready:
        raise _error('discovery_changed')
    option_type = getattr(sdk._sdk, 'ClaudeAgentOptions', None)
    if 'cli_path' not in getattr(option_type, '__dataclass_fields__', {}):
        raise _error('sdk_cli_unavailable')
    literals = _module_assignments(syntax)
    for constant in ('_THU_MUC_BIN_THEM', '_THU_MUC_BIN_WINDOWS', '_BIN_NHO_FILE'):
        if getattr(cli, constant, None) != ast.literal_eval(literals[constant]):
            raise _error('discovery_changed')
    regex_source = literals['_RX_BIEN_WIN']
    loaded_regex = cli._RX_BIEN_WIN
    if type(loaded_regex) is not type(re.compile('')):
        raise _error('discovery_changed')
    pattern = ast.literal_eval(regex_source.args[0])
    if loaded_regex.pattern != pattern or loaded_regex.flags != re.compile(pattern).flags:
        raise _error('discovery_changed')
    override = (os.getenv('NAOTA_STATE_DIR', '') or '').strip()
    state_dir = Path(override) if override else Path(cli.__file__).resolve().parent
    if not state_root.is_absolute() or state_dir != state_root:
        raise _error('discovery_state_unavailable')


# Resolving the executable the SDK would pick right now.


def _cached_cli_path(cli, state_root):
    # Like the ordinary helper, an already-loaded cache wins over what is on disk. _doc_bin_nho
    # is never called: it would fill process state during what must stay a metadata read.
    memo = cli._BIN_NHO
    if type(memo) is not dict or set(memo) != {'data'}:
        raise _error('discovery_changed')
    remembered_map = memo['data']
    if remembered_map is None:
        stored = state_root / cli._BIN_NHO_FILE
        if not stored.exists():
            return ''
        remembered_map = _strict_json(_read_stable(stored, MAX_SETTINGS_BYTES)[0])
    if type(remembered_map) is not dict:
        return ''
    remembered = remembered_map.get('claude') or ''
    if type(remembered) is not str:
        raise _error('discovery_unavailable')
    if remembered and os.path.isfile(remembered):
        return remembered
    return ''


def _current_sdk_cli(cli, state_root):
    chosen = (
        (os.environ.get('NAOTA_CLAUDE_CLI') or '').strip()
        or shutil.which('claude')
        or shutil.which('claude', path=cli._duong_dan_tim_binary())
        or _cached_cli_path(cli, state_root)
    )
    if not chosen or '_bundled' in chosen.replace('\\', '/'):
        raise _error('sdk_cli_unavailable')
    candidate = Path(chosen)
    if not candidate.is_absolute() or '..' in candidate.parts:
        raise _error('sdk_cli_unavailable')
    _regular_file_info(candidate)
    return candidate


def resolve_sdk_cli(claude_cli, claude_sdk_engine, state_root):
    """Return the executable the SDK would use now, with no cache writes and no probes.

    The answer ignores the runtime allowlist; create_pin checks that separately, so an unknown
    current binary can never be swapped for an older qualified one. Modules that were never
    loaded, and the SDK's bundled fallback, are not supported.
    """
    try:
        state = Path(state_root)
        _discovery_guard(claude_cli, claude_sdk_engine, state)
        found = _current_sdk_cli(claude_cli, state)
        found_identity = _identity(_regular_file_info(found))
        _discovery_guard(claude_cli, claude_sdk_engine, state)
        if _current_sdk_cli(claude_cli, state) != found:
            raise _error('discovery_changed')
        if _identity(_regular_file_info(found)) != found_identity:
            raise _error('discovery_changed')
        return found
    except (
        OSError,
        TypeError,
        AttributeError,
        KeyError,
        IndexError,
        SyntaxError,
        StopIteration,
        UnicodeError,
        RecursionError,
    ):
        raise _error('discovery_unavailable') from None


# The persisted selection: five non-secret fields, never filled in with defaults on failure.


def _field_text(candidate, max_length=512):
    usable = (
        isinstance(candidate, str)
        and 1 <= len(candidate) <= max_length
        and bool(candidate.strip())
        and all(ord(char) >= 32 for char in candidate)
    )
    if not usable:
        raise _error('invalid_field')
    try:
        candidate.encode('utf-8')
    except UnicodeError:
        raise _error('invalid_field') from None
    return candidate


def _closed_selection(fields):
    if not isinstance(fields, dict) or set(fields) != _SELECTION_KEYS:
        raise _error('invalid_fields')
    for key in _TEXT_KEYS:
        _field_text(fields[key])
    if type(fields['fast']) is not bool or fields['auth_mode'] not in _AUTH_MODES:
        raise _error('invalid_field')
    return dict(fields)


def _capture_selection(settings_path):
    content, identity = _read_stable(settings_path, MAX_SETTINGS_BYTES)
    try:
        settings = _strict_json(content)
    except (ValueError, UnicodeError, RecursionError):
        raise _error('invalid_json') from None
    model_block = settings.get('model') if isinstance(settings, dict) else None
    if not isinstance(model_block, dict):
        raise _error('model_missing')
    primary = model_block.get('main')
    primary = {} if primary is None else primary
    if not isinstance(primary, dict):
        raise _error('invalid_main')
    provider = primary.get('provider', '')
    chosen_model = primary.get('model', '')
    if provider == '' and chosen_model == '':
        # Older settings stored only the CLI engine flag and a Claude model name.
        if model_block.get('engine') != 'cli':
            raise _error('legacy_engine_unsupported')
        provider = 'anthropic-cli'
        chosen_model = model_block.get('claude_model')
    fields = {
        'provider': provider,
        'model': chosen_model,
        'reasoning': model_block.get('reasoning', 'off'),
        'fast': model_block.get('fast', False),
        'auth_mode': model_block.get('claude_auth', 'subscription'),
    }
    return _closed_selection(fields), identity


def read_selection(settings_path):
    """The persisted routing choice only; any failure raises instead of becoming a default."""
    return _capture_selection(settings_path)[0]


def selection_hash(value):
    """Digest of the five selection fields alone, so secret edits elsewhere do not move it."""
    canonical = json.dumps(
        _closed_selection(value),
        sort_keys=True,
        separators=(',', ':'),
        ensure_ascii=False,
        allow_nan=False,
    )
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def _supported_for_trial(selected):
    return (
        selected['provider'] == 'anthropic-cli'
        and selected['auth_mode'] == 'subscription'
        and not selected['fast']
        and selected['reasoning'] in _TRIAL_REASONING
    )


def create_pin(settings_path, cli_path):
    """Assemble the adapter's closed pin from a known binary digest; no auth or CLI probes."""
    selected, settings_identity = _capture_selection(settings_path)
    if not _supported_for_trial(selected):
        raise ValueError('unsupported_trial_configuration')
    try:
        executable = Path(cli_path)
        if not executable.is_absolute():
            raise _error('binary_not_absolute')
        cli_digest, executable_identity = _read_binary(executable, MAX_BINARY_BYTES)
        sdk_release = importlib.metadata.version('claude-agent-sdk')
        wanted = (cli_digest, sdk_release)
        known = [
            entry
            for entry in native.VERIFIED_NATIVE_RUNTIMES
            if entry[0] == sys.platform and entry[2:] == wanted
        ]
        if len(known) != 1:
            raise _error('runtime_unverified')
        profile_digest = native.profile_hash()
        pin = {
            'version': 1,
            'provider': selected['provider'],
            'engine_id': 'claude-sdk',
            'model': selected['model'],
            'reasoning': selected['reasoning'],
            'cli_path': str(executable),
            'cli_hash': cli_digest,
            'cli_version': known[0][1],
            'sdk_version': sdk_release,
            'profile_version': native.PROFILE_VERSION,
            'profile_hash': profile_digest,
        }
        # Constructing the adapter checks the schema only; verify() would run native probes.
        native.ClaudeTrialAdapter(pin)
        drifted = (
            importlib.metadata.version('claude-agent-sdk') != sdk_release
            or native.profile_hash() != profile_digest
        )
        if drifted:
            raise _error('capture_changed')
        again, again_identity = _capture_selection(settings_path)
        if (
            again != selected
            or again_identity != settings_identity
            or _identity(_regular_file_info(executable)) != executable_identity
        ):
            raise _error('capture_changed')
        return pin
    except (OSError, TypeError, importlib.metadata.PackageNotFoundError):
        raise _error('runtime_unavailable') from None
