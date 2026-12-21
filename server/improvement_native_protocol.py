"""Grammar of the private startup line and the wire packets. Pure code: no I/O, no authority.

The host alone authenticates the source, runtime, environment and retained incarnations. This
module only proves that each value serializes within its bounds and belongs to the right worker;
what a dispatch proof means, where a socket came from, phase ordering and durable ACK authority
stay with the callers. Guardian metadata never travels over this private channel.

Every rejection is the same `ValueError('invalid_private_native_protocol')`, so a caller learns
that a message is bad but never which rule failed.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import math
import re
import struct

MAX_PRIVATE_BYTES = 8 * 1024 * 1024
_PURPOSES = ('adapter_version', 'auth_status', 'sdk_version', 'query')
_ENV_PATHS = frozenset(
    (
        'PATH',
        'HOME',
        'USERPROFILE',
        'TEMP',
        'TMP',
        'NAOTA_STATE_DIR',
        'BRAINS_DIR',
        'OBSIDIAN_VAULT_PATH',
        'BRAIN_PATH',
        'SOURCES_PATH',
        'APPDATA',
        'LOCALAPPDATA',
    )
)
_ENV_FIXED = {
    'ENABLE_TOOL_SEARCH': 'false',
    'DISABLE_TELEMETRY': '1',
    'DISABLE_ERROR_REPORTING': '1',
    'DISABLE_NON_ESSENTIAL_MODEL_CALLS': '1',
    'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1',
    'PYTHONIOENCODING': 'utf-8',
}
_ENV_OPTIONAL = frozenset({'SYSTEMROOT', 'WINDIR', 'COMSPEC', 'PATHEXT'})
_ENV_REQUIRED = _ENV_PATHS | _ENV_FIXED.keys()
_ENV_ALLOWED = _ENV_REQUIRED | _ENV_OPTIONAL

_KINDS = ('trial', 'operation', 'preflight')
_HEX64 = re.compile('[0-9a-f]{64}')
_SAFE_ID = re.compile('[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}')
_ERROR_TYPE = re.compile('[A-Za-z_][A-Za-z0-9_]{0,127}')
_OPERATION_ROLES = (
    ('improver', 'improve_propose'),
    ('semantic_reviewer', 'improve_evaluate'),
    ('composer', 'improve_compose'),
)
_WORKER_STAMP = ('launch_nonce', 'worker_pid', 'worker_birth')
_STARTUP_FIELDS = {
    'version',
    'type',
    'kind',
    *_WORKER_STAMP,
    'private_share',
    'images',
    'request',
    'environment',
}
_BINDING_FIELDS = {'kind', *_WORKER_STAMP, 'identity', 'invocations'}
_PACKET_FIELDS = {'version', 'sequence', *_WORKER_STAMP, 'body'}
_RUNTIME_FIELDS = {
    'platform',
    'cli_hash',
    'sdk_version',
    'profile_hash',
    'managed_policy',
    'cli_version',
    'auth',
}
_IDENTITY_KEYS = {
    'trial': ('trial_id', 'attempt', 'input_hash'),
    'operation': ('operation_id', 'attempt', 'role', 'purpose', 'input_hash'),
}
_POLICY_STATES = ('absent', 'present', 'unknown')
_AUTH_TEXT_KEYS = ('method', 'provider', 'plan')
_MAX_NODES = 131072
_MAX_DEPTH = 32
_MAX_KEY = 32768
_INT_BOUND = 1 << 64
_SHARE_LIMIT = 4096
_FAILURE = 'invalid_private_native_protocol'
_FRAME_HEADER = struct.Struct('!I')
# Byte values the nesting scan reacts to: the two openers, the two closers, quote and backslash.
_OPENERS = frozenset(b'{[')
_CLOSERS = frozenset(b'}]')
_QUOTE_BYTE = ord('"')
_ESCAPE_BYTE = ord('\\')


def _invalid():
    raise ValueError(_FAILURE)


def _require(condition) -> None:
    if not condition:
        raise ValueError(_FAILURE)


def _is(value, kind, expected) -> bool:
    """Whether `value` has exactly the builtin type `kind` (no subclass) and equals `expected`."""
    return type(value) is kind and value == expected


# Scalars


def _fields(value, fields):
    """Require a plain dict whose keys are all strings and are exactly `fields`."""
    exact_dict = type(value) is dict
    _require(exact_dict and all(type(key) is str for key in value) and value.keys() == set(fields))


def _text(value, maximum=32768):
    _require(type(value) is str and 0 < len(value) <= maximum and '\x00' not in value)


def _digest(value):
    _require(type(value) is str and _HEX64.fullmatch(value) is not None)


def _uint(value, bits=64):
    _require(type(value) is int and 0 < value < 1 << bits)


def _scalar_fits(value, shape) -> bool:
    if shape is str:
        return len(value) <= MAX_PRIVATE_BYTES
    if shape is int:
        return abs(value) < _INT_BOUND
    if shape is float:
        return math.isfinite(value)
    return shape is bool or value is None


def _tree(value, depth=0, budget=None):
    """Allow only plain JSON builtins, with limits on depth, string length and node count.

    Types are compared exactly on purpose: a builtin subclass can redefine equality, a behaviour a
    copy would lose, so such a value is turned away at once.
    """
    nodes_left = budget if budget is not None else [_MAX_NODES]
    nodes_left[0] -= 1
    _require(depth <= _MAX_DEPTH and nodes_left[0] >= 0)
    shape = type(value)
    if shape is list:
        members = value
    elif shape is dict:
        _require(all(type(key) is str and len(key) <= _MAX_KEY for key in value))
        members = value.values()
    else:
        _require(_scalar_fits(value, shape))
        return
    for member in members:
        _tree(member, depth + 1, nodes_left)


# Canonical JSON


def _canonical(value):
    """The only accepted encoding: UTF-8, sorted keys, compact separators, no NaN."""
    _tree(value)
    try:
        text = json.dumps(
            value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False
        )
        data = text.encode('utf-8')
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise ValueError(_FAILURE)
    _require(0 < len(data) <= MAX_PRIVATE_BYTES)
    return data


def _check_nesting(raw: bytes) -> None:
    """Bound bracket depth by scanning bytes, before the recursive decoder sees anything."""
    in_string = after_backslash = False
    open_brackets = 0
    for byte in raw:
        if not in_string:
            if byte == _QUOTE_BYTE:
                in_string = True
            elif byte in _OPENERS:
                open_brackets += 1
                _require(open_brackets <= _MAX_DEPTH + 1)
            elif byte in _CLOSERS:
                open_brackets -= 1
                _require(open_brackets >= 0)
        elif after_backslash:
            after_backslash = False
        elif byte == _ESCAPE_BYTE:
            after_backslash = True
        elif byte == _QUOTE_BYTE:
            in_string = False
    _require(open_brackets == 0 and not in_string)


def _unique_object(items):
    unique = {}
    for key, member in items:
        _require(key not in unique)
        unique[key] = member
    return unique


def _bounded_int(text):
    _require(len(text.lstrip('-')) <= 20)
    return int(text)


def _no_constant(_name):
    raise ValueError(_FAILURE)


def _round_trip(value):
    """A fresh copy of `value` made by encoding it canonically and decoding it again."""
    return _parse(_canonical(value))


def _parse(raw):
    """Decode bytes that must already be canonical; anything that re-encodes differently fails."""
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_PRIVATE_BYTES)
    _check_nesting(raw)
    hooks = {
        'parse_int': _bounded_int,
        'parse_constant': _no_constant,
        'object_pairs_hook': _unique_object,
    }
    try:
        value = json.loads(raw.decode('utf-8'), **hooks)
    except (ValueError, UnicodeError, RecursionError):
        raise ValueError(_FAILURE)
    _require(_canonical(value) == raw)
    return value


# Pieces shared by startup and packets


def _share(value):
    """Require a non-empty base64 string written in its canonical form."""
    _text(value, _SHARE_LIMIT)
    try:
        decoded = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError(_FAILURE)
    _require(len(decoded) > 0 and base64.b64encode(decoded).decode('ascii') == value)


def _identity(kind, receipt):
    """Select and validate the identity fields of a trial or an operation receipt."""
    names = _IDENTITY_KEYS['trial'] if kind == 'trial' else _IDENTITY_KEYS['operation']
    _require(type(receipt) is dict and all(name in receipt for name in names))
    chosen = {name: receipt[name] for name in names}
    _digest(chosen['input_hash'])
    record_id, attempt = chosen[names[0]], chosen['attempt']
    _require(type(record_id) is str and _SAFE_ID.fullmatch(record_id) is not None)
    _require(type(attempt) is int and 1 <= attempt < 2**63)
    if kind != 'operation':
        return chosen
    role_pair = (chosen['role'], chosen['purpose'])
    _require(attempt in (1, 2) and role_pair in _OPERATION_ROLES)
    return chosen


def _invocations(kind, values, *, shares):
    """One entry for each expected purpose, in order, with distinct nonces and shares if sent."""
    purposes = _PURPOSES if kind != 'preflight' else _PURPOSES[:2]
    _require(type(values) is list and len(values) == len(purposes))
    entry_fields = {'purpose', 'nonce', 'share'} if shares else {'purpose', 'nonce'}
    seen_nonces = set()
    for entry, purpose in zip(values, purposes):
        _fields(entry, entry_fields)
        _require(_is(entry['purpose'], str, purpose))
        _digest(entry['nonce'])
        _require(entry['nonce'] not in seen_nonces)
        seen_nonces.add(entry['nonce'])
        if shares:
            _share(entry['share'])


def _worker_stamp(value) -> None:
    _digest(value['launch_nonce'])
    _uint(value['worker_pid'], 32)
    _uint(value['worker_birth'])


# startup2


def _startup_request(kind, request):
    if kind == 'preflight':
        _fields(request, {'version', 'config_pin'})
    else:
        _fields(request, {'version', 'config_pin', 'workspace_root', 'receipt', 'capability_hash'})
    _require(_is(request['version'], int, 1) and type(request['config_pin']) is dict)
    if kind != 'preflight':
        _text(request['workspace_root'])
        _digest(request['capability_hash'])
        _identity(kind, request['receipt'])


def _startup_environment(environment):
    """Every required name is set, nothing outside the allowed names, fixed values unchanged."""
    _require(type(environment) is dict)
    present = environment.keys()
    _require(_ENV_REQUIRED <= present <= _ENV_ALLOWED)
    for name, setting in environment.items():
        _text(setting)
        _require(name not in _ENV_FIXED or _ENV_FIXED[name] == setting)


def validate_startup2(value):
    _tree(value)
    _fields(value, _STARTUP_FIELDS)
    _require(_is(value['version'], int, 2) and _is(value['type'], str, 'startup2'))
    kind = value['kind']
    _require(type(kind) is str and kind in _KINDS)
    _worker_stamp(value)
    _share(value['private_share'])
    _invocations(kind, value['images'], shares=True)
    _startup_request(kind, value['request'])
    _startup_environment(value['environment'])
    return _round_trip(value)


def encode_startup2(value):
    encoded = _canonical(validate_startup2(value)) + b'\n'
    _require(len(encoded) <= MAX_PRIVATE_BYTES)
    return encoded


def decode_startup2(raw):
    framed = type(raw) is bytes and len(raw) <= MAX_PRIVATE_BYTES and raw.endswith(b'\n')
    _require(framed)
    without_newline = raw[:-1]
    return validate_startup2(_parse(without_newline))


def worker_binding(startup):
    """Facts fixed at startup that every later packet must match: stamp, identity, invocations."""
    startup = validate_startup2(startup)
    kind = startup['kind']
    bound = {'kind': kind, **{name: startup[name] for name in _WORKER_STAMP}}
    bound['identity'] = (
        {} if kind == 'preflight' else _identity(kind, startup['request']['receipt'])
    )
    bound['invocations'] = [
        {'purpose': image['purpose'], 'nonce': image['nonce']} for image in startup['images']
    ]
    return bound


def _binding(value):
    _tree(value)
    _fields(value, _BINDING_FIELDS)
    kind = value['kind']
    _require(type(kind) is str and kind in _KINDS)
    _worker_stamp(value)
    _invocations(kind, value['invocations'], shares=False)
    identity_names = set() if kind == 'preflight' else _identity(kind, value['identity']).keys()
    _fields(value['identity'], identity_names)


# Packet bodies


def _worker_error(body, kind):
    _fields(body, _WORKER_ERROR_FIELDS)
    _require(_is(body['reason'], str, kind + '_worker_failed'))
    failure_type = body['error_type']
    _require(type(failure_type) is str and _ERROR_TYPE.fullmatch(failure_type) is not None)


_WORKER_ERROR_FIELDS = {'type', 'reason', 'error_type'}
_PREFLIGHT_FIELDS = {'type', 'runtime'}
_DISPATCH_FIELDS = {
    'type',
    'purpose',
    'nonce',
    'native_pid',
    'native_birth',
    'dispatch_hash',
    'dispatch',
}


def _dispatch_observed(body, binding):
    _fields(body, _DISPATCH_FIELDS)
    purpose, nonce = body['purpose'], body['nonce']
    _require(type(purpose) is str and type(nonce) is str)
    invoked = {(entry['purpose'], entry['nonce']) for entry in binding['invocations']}
    _require((purpose, nonce) in invoked)
    _uint(body['native_pid'], 32)
    _uint(body['native_birth'])
    _digest(body['dispatch_hash'])
    dispatch = body['dispatch']
    _require(type(dispatch) is dict)
    _require(hashlib.sha256(_canonical(dispatch)).hexdigest() == body['dispatch_hash'])


def _preflight_complete(body, kind):
    _require(kind == 'preflight')
    _fields(body, _PREFLIGHT_FIELDS)
    facts = body['runtime']
    _fields(facts, _RUNTIME_FIELDS)
    _require(_is(facts['platform'], str, 'win32'))
    _digest(facts['cli_hash'])
    _digest(facts['profile_hash'])
    _text(facts['sdk_version'], 128)
    _text(facts['cli_version'], 128)
    policy = facts['managed_policy']
    _require(type(policy) is str and policy in _POLICY_STATES)
    login = facts['auth']
    _fields(login, {'logged_in', *_AUTH_TEXT_KEYS})
    _require(type(login['logged_in']) is bool)
    for label in _AUTH_TEXT_KEYS:
        if login[label] is not None:
            _text(login[label], 128)


def _role_extras(kind) -> dict:
    """Body fields beyond type and identity for each attempt-bound worker packet."""
    if kind == 'trial':
        return {
            'worker_ready': {'capability_hash'},
            'engine_start_requested': set(),
            'engine_event': {'event'},
            'worker_complete': {'fixture_events', 'tool_denials'},
            'fixture_event': {'event'},
        }
    return {
        'worker_ready': {'capability_hash'},
        'engine_start_requested': set(),
        'engine_event': {'event'},
        'worker_complete': {'tool_denials'},
    }


def _role_event(body, kind, identity, purpose):
    """Worker packets that carry the attempt identity: ready, start request, events, completion."""
    extras = _role_extras(kind)
    _require(kind != 'preflight' and purpose in extras)
    _fields(body, {'type', *identity} | extras[purpose])
    if purpose == 'worker_ready':
        _digest(body['capability_hash'])
    elif purpose == 'worker_complete':
        _require(type(body['tool_denials']) is list)
        if kind == 'trial':
            _require(type(body['fixture_events']) is list)
    elif purpose in ('engine_event', 'fixture_event'):
        event = body['event']
        _require(type(event) is dict)
        if purpose == 'engine_event':
            _require(type(event.get('type')) is str)


def _same_identity(body, identity) -> None:
    # A packet that bears the identity repeats each identity value exactly, its type included.
    for name, expected in identity.items():
        echoed = body[name]
        _require(type(echoed) is type(expected) and echoed == expected)


# Checks for worker packets that do not repeat the attempt identity, keyed by packet type.
_UNBOUND_BODIES = {
    'endpoints_adopted': lambda body, binding: _fields(body, {'type'}),
    'worker_error': lambda body, binding: _worker_error(body, binding['kind']),
    'dispatch_observed': _dispatch_observed,
    'preflight_complete': lambda body, binding: _preflight_complete(body, binding['kind']),
}


def _body(body, binding, direction):
    _require(type(body) is dict and type(body.get('type')) is str)
    kind = binding['kind']
    identity = binding['identity']
    purpose = body['type']
    if direction == 'host':
        _require(purpose == 'engine_start_ack' and kind != 'preflight')
        _fields(body, set(identity) | {'type'})
        _same_identity(body, identity)
        return
    check = _UNBOUND_BODIES.get(purpose)
    if check is not None:
        check(body, binding)
        return
    _role_event(body, kind, identity, purpose)
    _same_identity(body, identity)


# packet2


def validate_private_packet2(value, *, binding, direction, expected_sequence):
    _binding(binding)
    _tree(value)
    _require(type(direction) is str and direction in ('worker', 'host'))
    _uint(expected_sequence, 63)
    _fields(value, _PACKET_FIELDS)
    _require(_is(value['version'], int, 2))
    sequence = value['sequence']
    _uint(sequence, 63)
    _require(sequence == expected_sequence)
    for name in _WORKER_STAMP:
        _require(type(value[name]) is type(binding[name]) and value[name] == binding[name])
    _body(value['body'], binding, direction)
    return _round_trip(value)


def encode_private_packet2(value, *, binding, direction, expected_sequence):
    checked = validate_private_packet2(
        value, binding=binding, direction=direction, expected_sequence=expected_sequence
    )
    data = _canonical(checked)
    return _FRAME_HEADER.pack(len(data)) + data


def decode_private_packet2(frame, *, binding, direction, expected_sequence):
    _require(type(frame) is bytes and len(frame) >= _FRAME_HEADER.size)
    (length,) = _FRAME_HEADER.unpack(frame[: _FRAME_HEADER.size])
    _require(0 < length <= MAX_PRIVATE_BYTES and len(frame) - _FRAME_HEADER.size == length)
    decoded = _parse(frame[_FRAME_HEADER.size :])
    return validate_private_packet2(
        decoded, binding=binding, direction=direction, expected_sequence=expected_sequence
    )
