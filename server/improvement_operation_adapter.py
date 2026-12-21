"""Run a real operation identity on the native engine the pin selected."""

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
# Fields of the request that the workspace receipt must carry with identical values.
_RECEIPT_FIELDS = ('operation_id', 'attempt', 'role', 'purpose')
_REQUEST_FIELDS = frozenset(('version', 'deadline_at', *_RECEIPT_FIELDS, *_HASH_FIELDS))
_SUPPORTED_VERSIONS = (1,)
_SUPPORTED_ATTEMPTS = (1, 2)


def _exact_int_in(value, choices) -> bool:
    return type(value) is int and value in choices


def _deadline_open(deadline) -> bool:
    if type(deadline) not in (int, float) or not math.isfinite(deadline):
        return False
    return deadline > time.time()


def _check_request(request) -> None:
    """Reject a badly shaped request, an unknown version or attempt, or a deadline gone by."""
    _fields(request, set(_REQUEST_FIELDS))
    known = _exact_int_in(request['version'], _SUPPORTED_VERSIONS) and _exact_int_in(
        request['attempt'], _SUPPORTED_ATTEMPTS
    )
    if not known:
        raise ValueError('invalid_operation_execution_request')
    if not _deadline_open(request['deadline_at']):
        raise ValueError('operation_deadline_expired')
    for name in _HASH_FIELDS:
        _digest(request[name])


class ClaudeOperationAdapter:
    """Operation runs on top of the trial adapter, borrowing its pin checks and native boundary."""

    def __init__(self, config_pin, *, workspace=None, before_engine_start=None):
        # Verification comes from the selected runtime's trial adapter; no Trial is opened here.
        self._native = ClaudeTrialAdapter(config_pin)
        self.pin = self._native.pin
        if not (workspace is None or type(workspace) is OperationWorkspace):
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
        for name in _RECEIPT_FIELDS:
            if request[name] != receipt[name]:
                return True
        expected = request['engine_config_hash']
        if expected != manifest['engine_config_hash']:
            return True
        return expected != _hash(self.pin)

    def _from_native_parent(self, request, receipt, manifest, on_closing_observations):
        """Packet stream through the native parent boundary (manifest version 2)."""
        parent = self._native._native_boundary
        if parent is None:
            raise ValueError('operation_native_parent_unbound')
        from improvement_operation_profile import operation_system_prompt

        return parent.execute(
            'operation',
            request,
            receipt,
            adapter=self._native,
            workspace_root=self.workspace.root,
            brain_id=manifest['brain_id'],
            before_engine_start=self.before_engine_start,
            system_prompt=operation_system_prompt(manifest),
            tool_policy='fixture_only',
            on_closing_observations=on_closing_observations,
        )

    async def _from_legacy_worker(self, request, receipt, manifest):
        """Packet stream through the older worker transport, once the capability still matches."""
        if self._native._native_boundary is not None:
            raise ValueError('operation_native_parent_legacy_input')
        verified = await _verify_owned(self)
        same_capability = verified.get('capability_hash') == request['capability_hash']
        if not (verified.get('supported') and same_capability):
            raise ValueError('operation_capability_drift')
        from improvement_native_transport import execute_worker

        return execute_worker(
            'operation',
            request,
            receipt,
            config_pin=self.pin,
            workspace_root=self.workspace.root,
            brain_id=manifest['brain_id'],
            before_engine_start=self.before_engine_start,
        )

    async def execute(self, request, workspace, *, on_closing_observations=None):
        if self.workspace is None or not callable(self.before_engine_start):
            raise ValueError('operation_start_boundary_unbound')
        frozen_request = _frozen(request)
        receipt = _frozen(workspace)
        _check_request(frozen_request)
        manifest = await asyncio.to_thread(self.workspace.validate, receipt)
        if self._config_moved(frozen_request, receipt, manifest):
            raise ValueError('operation_configuration_drift')
        if manifest['version'] != 2:
            stream = await self._from_legacy_worker(frozen_request, receipt, manifest)
        else:
            stream = self._from_native_parent(
                frozen_request, receipt, manifest, on_closing_observations
            )
        async with aclosing(stream) as packets:
            async for packet in packets:
                yield packet
