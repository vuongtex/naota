"""Run one real operation identity on the native engine selected by the config pin.

The adapter adds operation runs on top of the trial adapter: pin verification, native authority
and the native boundary all belong to that adapter, and no Trial is ever opened from here.
"""

from __future__ import annotations

import asyncio
import math
import time
from contextlib import aclosing

# Record checks shared with trials, and the trial adapter this one wraps.
from improvement_cases import _digest, _fields, _frozen
from improvement_claude import _verify_owned, ClaudeTrialAdapter
from improvement_operation_workspace import OperationWorkspace
from improvement_store import _hash

# Fields that the workspace receipt must echo with identical values.
_ECHOED = ('operation_id', 'attempt', 'role', 'purpose')
_DIGESTS = ('engine_config_hash', 'capability_hash')
_ALLOWED_KEYS = {'version', 'deadline_at', *_ECHOED, *_DIGESTS}
_MALFORMED = 'invalid_operation_execution_request'


def _is_int(value, *accepted) -> bool:
    """An exact int (bool excluded) from the accepted values."""
    return type(value) is int and value in accepted


def _validate(request) -> None:
    """Refuse unknown fields, an unknown version or attempt, a past deadline or a bad digest."""
    _fields(request, set(_ALLOWED_KEYS))
    if not (_is_int(request['version'], 1) and _is_int(request['attempt'], 1, 2)):
        raise ValueError(_MALFORMED)
    deadline = request['deadline_at']
    still_open = (
        type(deadline) in (int, float) and math.isfinite(deadline) and deadline > time.time()
    )
    if not still_open:
        raise ValueError('operation_deadline_expired')
    for name in _DIGESTS:
        _digest(request[name])


class ClaudeOperationAdapter:
    """Operation runs through the trial adapter of the pinned runtime."""

    def __init__(self, config_pin, *, workspace=None, before_engine_start=None):
        # Verification happens inside the trial adapter of the selected runtime.
        self._native = ClaudeTrialAdapter(config_pin)
        self.pin = self._native.pin
        if workspace is not None and type(workspace) is not OperationWorkspace:
            raise TypeError('concrete_operation_workspace_required')
        self.workspace = workspace
        self.before_engine_start = before_engine_start

    def verify(self):
        return self._native.verify()

    async def verify_async(self):
        return await self._native.verify_async()

    def bind_native_authority(self, assets, principal, *, scope_hash, current, lock=None):
        self._native.bind_native_authority(
            assets, principal, scope_hash=scope_hash, current=current, lock=lock
        )

    def _drifted(self, request, receipt, manifest) -> bool:
        """True when the receipt, the manifest or the pin disagree with the request."""
        pinned = request['engine_config_hash']
        echoes_match = all(request[key] == receipt[key] for key in _ECHOED)
        return not (
            echoes_match and pinned == manifest['engine_config_hash'] and pinned == _hash(self.pin)
        )

    def _parent_stream(self, request, receipt, manifest, on_closing_observations):
        """Version 2 manifests: packets come from the bound native parent boundary."""
        parent = self._native._native_boundary
        if parent is None:
            raise ValueError('operation_native_parent_unbound')
        import improvement_operation_profile

        prompt = improvement_operation_profile.operation_system_prompt(manifest)
        return parent.execute(
            'operation',
            request,
            receipt,
            adapter=self._native,
            workspace_root=self.workspace.root,
            brain_id=manifest['brain_id'],
            before_engine_start=self.before_engine_start,
            system_prompt=prompt,
            tool_policy='fixture_only',
            on_closing_observations=on_closing_observations,
        )

    async def _worker_stream(self, request, receipt, manifest):
        """Older manifests: the worker transport, once the native capability still matches."""
        parent = self._native._native_boundary
        if parent is not None:
            raise ValueError('operation_native_parent_legacy_input')
        report = await _verify_owned(self)
        if not report.get('supported') or report.get('capability_hash') != request['capability_hash']:
            raise ValueError('operation_capability_drift')
        import improvement_native_transport

        return improvement_native_transport.execute_worker(
            'operation',
            request,
            receipt,
            config_pin=self.pin,
            workspace_root=self.workspace.root,
            brain_id=manifest['brain_id'],
            before_engine_start=self.before_engine_start,
        )

    async def execute(self, request, workspace, *, on_closing_observations=None):
        ready = self.workspace is not None and callable(self.before_engine_start)
        if not ready:
            raise ValueError('operation_start_boundary_unbound')
        request = _frozen(request)
        receipt = _frozen(workspace)
        _validate(request)
        layout = await asyncio.to_thread(self.workspace.validate, receipt)
        if self._drifted(request, receipt, layout):
            raise ValueError('operation_configuration_drift')
        if layout['version'] == 2:
            source = self._parent_stream(request, receipt, layout, on_closing_observations)
        else:
            source = await self._worker_stream(request, receipt, layout)
        async with aclosing(source) as stream:
            async for item in stream:
                yield item
