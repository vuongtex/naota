"""Improvement metadata routes (M0) that only the brain owner may call, imported on demand.

Nothing here runs trials or activates a candidate conditionally."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass  # the deps bundle handed in by main
from pathlib import Path
from typing import Callable

from fastapi import Request
from fastapi.responses import JSONResponse  # every route answers in JSON

import localefmt
# Snapshotting a source file before it becomes a candidate.
from improvement_assets import capture_source
# Failures the routes report as JSON, and who is calling.
from improvement_blobs import AssetUnavailable
from improvement_store import ConflictError, SchemaError
from resonance_store import Principal

# `manual_apply` (M2E): the owner can hand an authorized candidate to one assistant chat.
# `activation` is False on purpose: no conditional or automatic activation is built.
CAPABILITIES = {'capture': True, 'trial': False, 'activation': False, 'manual_apply': True}

# Errors a route answers with JSON rather than letting the request crash.
_HANDLED = (ValueError, PermissionError, AssetUnavailable, SchemaError, OSError)
# Errors whose message is a code the host wrote itself, so it may be returned to the client.
_CODED = (ValueError, PermissionError, AssetUnavailable, SchemaError)
_POLICY_MODES = ('off', 'suggest')
_NO_POLICY = {'mode': 'suggest', 'version': 0}
_EVENT_KEY_LENGTH = range(8, 161)


@dataclass
class ImprovementApiDeps:
    read_store: Callable[[], object]
    write_store: Callable[[], object]
    resolve_brain: Callable[[str], str]
    agent_key: Callable[[str, str], str] = lambda root, slug: ''


def _plain_folder_name(name):
    return bool(name) and name not in ('.', '..') and not any(ch in name for ch in '/\\:')


def strict_brain(value: str, *, default_root: Path | str, brains_root: Path | str) -> str:
    """Turn the brain the caller named into its real folder; the chat fallback never applies."""
    requested = str(value or '').strip()
    if requested == 'brain':
        candidate = Path(default_root)
    else:
        requested = requested.removeprefix('path:')
        candidate = Path(requested)
        if not candidate.is_absolute():
            if not _plain_folder_name(requested):
                raise ValueError('unknown_brain')
            candidate = Path(brains_root) / requested
    if not candidate.is_dir():
        raise ValueError('unknown_brain')
    return str(candidate.resolve(strict=True))


async def _body(request: Request, required: set[str], optional: set[str] | None = None) -> dict:
    try:
        payload = await request.json()
    except Exception as exc:
        raise ValueError('invalid_json') from exc
    if not isinstance(payload, dict):
        raise ValueError('invalid_fields')
    keys = set(payload)
    if not required <= keys or keys - required - (optional or set()):
        raise ValueError('invalid_fields')
    event_key = payload.get('event_key')
    if not isinstance(event_key, str) or len(event_key) not in _EVENT_KEY_LENGTH:
        raise ValueError('invalid_event_key')
    return payload


def _status_and_text(error: Exception):
    if isinstance(error, ConflictError):
        message = localefmt.chu(
            'Phiên bản đã đổi. Hãy tải lại trước khi quyết định.',
            'The version changed. Refresh before deciding.',
        )
        return 409, message
    if isinstance(error, PermissionError):
        message = localefmt.chu(
            'Không thể thực hiện trong phạm vi hiện tại.', 'Unavailable in the current scope.'
        )
        return (404 if str(error).endswith('unavailable') else 403), message
    if isinstance(error, (AssetUnavailable, SchemaError, OSError)):
        message = localefmt.chu(
            'Chưa đọc được dữ liệu cải tiến. Hãy thử lại.',
            'Improvement data is unavailable. Try again.',
        )
        return 503, message
    message = localefmt.chu(
        'Thông tin cải tiến hoặc bộ não chưa hợp lệ.',
        'Invalid improvement data or brain selection.',
    )
    return (404 if str(error) == 'unknown_brain' else 422), message


def _error(error: Exception) -> JSONResponse:
    status, text = _status_and_text(error)
    # The reason is always a host code; source bytes and storage paths never leave the server.
    code = str(error) if isinstance(error, _CODED) else 'storage_unavailable'
    return JSONResponse({'ok': False, 'error': text, 'reason': code}, status_code=status)


def _in_thread(fn, *args, **kwargs):
    return asyncio.to_thread(fn, *args, **kwargs)


def register(app, deps: ImprovementApiDeps):
    async def owner_of(brain):
        brain_root = await _in_thread(deps.resolve_brain, brain)
        return Principal('owner', 'owner', brain_root)

    async def policy_and_store(principal):
        reader = await _in_thread(deps.read_store)
        if not reader:
            return dict(_NO_POLICY), reader
        return await _in_thread(reader.get_policy, principal), reader

    async def run_for_owner(brain, handler):
        # Each route speaks for the owner of the named brain; known failures become JSON.
        try:
            return await handler(await owner_of(brain))
        except _HANDLED as exc:
            return _error(exc)

    def policy_reply(policy):
        return {'ok': True, 'policy': policy, 'capabilities': dict(CAPABILITIES)}

    @app.get('/improvement-policy')
    async def improvement_policy(brain: str = 'brain'):
        async def handler(principal):
            current, _store = await policy_and_store(principal)
            return policy_reply(current)

        return await run_for_owner(brain, handler)

    @app.put('/improvement-policy')
    async def improvement_set_policy(request: Request, brain: str = 'brain'):
        async def handler(principal):
            fields = await _body(request, {'mode', 'expected_version', 'event_key'})
            version = fields['expected_version']
            if fields['mode'] not in _POLICY_MODES or type(version) is not int:
                raise ValueError('unsupported_improvement_policy')
            writer = await _in_thread(deps.write_store)
            updated = await _in_thread(
                writer.set_policy,
                principal,
                fields['mode'],
                expected_version=version,
                event_key=fields['event_key'],
            )
            return policy_reply(updated)

        return await run_for_owner(brain, handler)

    @app.get('/improvement-targets')
    async def improvement_targets(brain: str = 'brain'):
        async def handler(principal):
            _policy, reader = await policy_and_store(principal)
            listed = await _in_thread(reader.targets, principal) if reader else []
            return {'ok': True, 'targets': listed}

        return await run_for_owner(brain, handler)

    @app.post('/improvement-targets/capture')
    async def improvement_capture(request: Request, brain: str = 'brain'):
        async def handler(principal):
            fields = await _body(request, {'kind', 'slug', 'event_key'}, {'expected_generation'})
            current, _store = await policy_and_store(principal)
            if current['mode'] == 'off':
                raise PermissionError('improvement_disabled')
            brain_root = principal.brain_id
            slug = fields['slug']
            source, content = await _in_thread(
                capture_source,
                Path(brain_root),
                fields['kind'],
                slug,
                agent_identity=lambda: deps.agent_key(brain_root, slug),
            )
            writer = await _in_thread(deps.write_store)
            record = await _in_thread(
                writer.capture,
                principal,
                source,
                content,
                event_key=fields['event_key'],
                expected_generation=fields.get('expected_generation'),
            )
            return {'ok': True, 'capture': record}

        return await run_for_owner(brain, handler)

    @app.get('/improvement-targets/{target_id}/revisions')
    async def improvement_revisions(target_id: str, brain: str = 'brain'):
        async def handler(principal):
            _policy, reader = await policy_and_store(principal)
            if reader is None:
                raise PermissionError('target_unavailable')
            listed = await _in_thread(reader.revisions, principal, target_id)
            return {'ok': True, 'revisions': listed}

        return await run_for_owner(brain, handler)

    @app.post('/improvement-targets/{target_id}/retire')
    async def improvement_retire(target_id: str, request: Request, brain: str = 'brain'):
        async def handler(principal):
            fields = await _body(request, {'expected_generation', 'event_key'})
            reader = await _in_thread(deps.read_store)
            if reader is None:
                raise PermissionError('target_unavailable')
            # Listing the revisions first proves this owner can see the target at all.
            await _in_thread(reader.revisions, principal, target_id)
            writer = await _in_thread(deps.write_store)
            record = await _in_thread(
                writer.retire,
                principal,
                target_id,
                expected_generation=fields['expected_generation'],
                event_key=fields['event_key'],
            )
            return {'ok': True, 'target': record}

        return await run_for_owner(brain, handler)

    return deps
