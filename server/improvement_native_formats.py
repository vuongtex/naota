"""Pick an input format version from the exact profile the host pinned, never from a request.

The native versions are planned support only: choosing them does not qualify, register or
switch any runtime. Older profile versions keep the formats they always had."""

NATIVE_PROFILE_VERSION = 'claude-owned-images-v3'
# Format version per surface: (older profiles, the native profile).
_FORMATS = {'baseline': (1, 5), 'view': (3, 4), 'operation': (1, 2)}
# Error codes callers match on.
_SURFACE_INVALID = 'native_input_surface_invalid'
_PROFILE_INVALID = 'native_input_profile_invalid'
_PROFILE_DRIFT = 'native_input_profile_drift'


def _native_pin_matches(pin) -> bool:
    import improvement_claude as claude

    # The adapter validates the full configuration grammar while being built, without starting a
    # runtime or touching any account, source or process.
    resolved = claude.ClaudeTrialAdapter(pin).pin
    return (
        resolved['provider'] == 'anthropic-cli'
        and resolved['engine_id'] == 'claude-sdk'
        and resolved['profile_hash'] == claude.profile_hash()
    )


def input_version(profile_pin, surface):
    """Input format version for `surface` under the pinned engine profile `profile_pin`."""
    if type(surface) is not str or surface not in _FORMATS:
        raise ValueError(_SURFACE_INVALID)
    if type(profile_pin) is not dict:
        raise ValueError(_PROFILE_INVALID)
    legacy, native = _FORMATS[surface]
    if profile_pin.get('profile_version') != NATIVE_PROFILE_VERSION:
        return legacy
    if not _native_pin_matches(profile_pin):
        raise ValueError(_PROFILE_DRIFT)
    return native
