"""Execute a real operation identity on the native engine that the pin chose."""

from __future__ import annotations

import asyncio
import math
import time
from contextlib import aclosing

from improvement_cases import _digest, _fields, _frozen
from improvement_claude import ClaudeTrialAdapter, _verify_owned
from improvement_operation_workspace import OperationWorkspace
from improvement_store import _hash

_HASH_FIELDS = ('engine_config_hash', 'capability_hash')
# Request fields the workspace receipt has to repeat with exactly the same values.
_RECEIPT_FIELDS = ('operation_id', 'attempt', 'role', 'purpose')
_REQUEST_FIELDS = frozenset(('version', 'deadline_at', *_RECEIPT_FIELDS, *_HASH_FIELDS))
_SUPPORTED_VERSIONS = (1,)
_SUPPORTED_ATTEMPTS = (1, 2)


def _exact_int_in(value, choices) -> bool:
    return type(value) is int and value in choices


def _deadline_open(deadline) -> bool:
    usable = type(deadline) in (int, float) and math.isfinite(deadline)
    return usable and deadline > time.time()


def _check_request(request) -> None:
    """Refuse a malformed request, a version or attempt we do not know, or a passed deadline."""
    _fields(request, set(_REQUEST_FIELDS))
    if not _exact_int_in(request['version'], _SUPPORTED_VERSIONS):
        raise ValueError('invalid_operation_execution_request')
    if not _exact_int_in(request['attempt'], _SUPPORTED_ATTEMPTS):
        raise ValueError('invalid_operation_execution_request')
    if not _deadline_open(request['deadline_at']):
        raise ValueError('operation_deadline_expired')
    for name in _HASH_FIELDS:
        _digest(request[name])


class ClaudeOperationAdapter:
    """Operation runs layered on the trial adapter, reusing its pin checks and native boundary."""

    def __init__(self, config_pin, *, workspace=None, before_engine_start=None):
        # The selected runtime's trial adapter does the verifying; no Trial is opened by this.
        native = ClaudeTrialAdapter(config_pin)
        self._native = native
        self.pin = native.pin
        if workspace is not None and type(workspace) is not OperationWorkspace:
            raise TypeError('concrete_operation_workspace_required')
        self.workspace = workspace
        self.before_engine_start = before_engine_start

    def verify(self):
        return self._native.verify()

    def bind_native_authority(self, assets, principal, *, scope_hash, current, lock=None):
        self._native.bind_native_authority(
            assets, principal, scope_hash=scope_hash, current=current, lock=lock
        )

    async def verify_async(self):
        return await self._native.verify_async()

    def _config_moved(self, request, receipt, manifest) -> bool:
        if any(request[name] != receipt[name] for name in _RECEIPT_FIELDS):
            return True
        wanted = request['engine_config_hash']
        return wanted != manifest['engine_config_hash'] or wanted != _hash(self.pin)

    def _from_native_parent(self, request, receipt, manifest, on_closing_observations):
        """Packets from the native parent boundary (manifest version 2)."""
        boundary = self._native._native_boundary
        if boundary is None:
            raise ValueError('operation_native_parent_unbound')
        import improvement_operation_profile as profile

        return boundary.execute(
            'operation',
            request,
            receipt,
            adapter=self._native,
            workspace_root=self.workspace.root,
            brain_id=manifest['brain_id'],
            before_engine_start=self.before_engine_start,
            system_prompt=profile.operation_system_prompt(manifest),
            tool_policy='fixture_only',
            on_closing_observations=on_closing_observations,
        )

    async def _from_legacy_worker(self, request, receipt, manifest):
        """Packets from the older worker transport, provided the capability still matches."""
        boundary = self._native._native_boundary
        if boundary is not None:
            raise ValueError('operation_native_parent_legacy_input')
        report = await _verify_owned(self)
        if (
            not report.get('supported')
            or report.get('capability_hash') != request['capability_hash']
        ):
            raise ValueError('operation_capability_drift')
        import improvement_native_transport as transport

        return transport.execute_worker(
            'operation',
            request,
            receipt,
            config_pin=self.pin,
            workspace_root=self.workspace.root,
            brain_id=manifest['brain_id'],
            before_engine_start=self.before_engine_start,
        )

    async def execute(self, request, workspace, *, on_closing_observations=None):
        bound = self.workspace is not None and callable(self.before_engine_start)
        if not bound:
            raise ValueError('operation_start_boundary_unbound')
        frozen_request = _frozen(request)
        receipt = _frozen(workspace)
        _check_request(frozen_request)
        manifest = await asyncio.to_thread(self.workspace.validate, receipt)
        if self._config_moved(frozen_request, receipt, manifest):
            raise ValueError('operation_configuration_drift')
        if manifest['version'] == 2:
            stream = self._from_native_parent(
                frozen_request, receipt, manifest, on_closing_observations
            )
        else:
            stream = await self._from_legacy_worker(frozen_request, receipt, manifest)
        async with aclosing(stream) as packets:
            async for packet in packets:
                yield packet
