"""Blank Naota's own secrets in the environment of every Claude Code turn.

The Agent SDK starts `claude` with the full server environment, and the options can only
override single names. A `printenv` from the agent could otherwise print the admin password or a
Naota token straight into a transcript or a log. Each such name (taken from
`child_env.blanked()`; the idea is referenced from Harness2 fix #37) therefore goes into the
options' env as an empty string.

This lives in its own module because `claude_sdk_engine.py` has to stay identical to the source
the native trial path was qualified against
(docs/superpowers/evidence/2026-10-25-m5-native-qualification-cli310.json). So, like
claude_secret_hook.py, it wraps `ClaudeSDK._options` from outside. `claude_cli` installs it
wherever a Claude engine is built, ahead of the secret hook, which must stay the outermost layer.
Options built for a qualified trial profile (`trial_profile`) are left alone.
"""

from __future__ import annotations

import contextlib

_MARK = '_naota_env_scrub'


def add_to_options(opts):
    """Merge blanked Naota secrets into a built ClaudeAgentOptions over its existing env.

    The same `opts` comes back; None or an object with no `env` attribute is not touched.
    """
    if opts is not None and hasattr(opts, 'env'):
        import child_env

        blanks = child_env.blanked()
        if blanks:
            opts.env = {**(getattr(opts, 'env', None) or {}), **blanks}
    return opts


def _layers(method):
    """Yield `method` and every function under it along the `__wrapped__` chain."""
    while method is not None:
        yield method
        method = getattr(method, '__wrapped__', None)


def _already_wrapped(method) -> bool:
    """Whether some layer of `method` already carries this module's mark."""
    return any(getattr(layer, _MARK, False) for layer in _layers(method))


def install() -> bool:
    """Put the scrub around `ClaudeSDK._options`; repeated calls add no second layer."""
    import claude_sdk_engine

    cls = claude_sdk_engine.ClaudeSDK
    inner = cls._options
    if not _already_wrapped(inner):

        def scrubbed_options(self):
            result = inner(self)
            if getattr(self, 'trial_profile', None) is None:
                # A scrub that breaks must never stop the turn from starting.
                with contextlib.suppress(Exception):
                    result = add_to_options(result)
            return result

        setattr(scrubbed_options, _MARK, True)
        scrubbed_options.__wrapped__ = inner
        cls._options = scrubbed_options
    return True
