"""Plugins page: put one plugin onto the machine from a .zip the owner uploads.

What gets installed is someone else's Python running inside our server, so the same two guards as
`routes/packs.py` hold here:

- A real signed-in session is required on every route, even when `gate_active()` reports False
  (a local install without a password). API tokens are refused outright, so no script can push
  code onto the machine by itself.
- Installing is a two step handshake. `POST /plugins/inspect` checks the zip, stages it and returns
  the plan plus its `sha256`; `POST /plugins/install` then accepts only that very sha256.

A whole store pack dropped on this page is still handled: `inspect` swaps in the report of the
PACK inspector, tagged `kind: "pack"`, so the dashboard shows the pack confirmation and goes
through `/packs/install`. Packs and plugins thereby share one installer and one rulebook."""

from collections.abc import Callable
from dataclasses import dataclass

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse

import localefmt, pack_install, plugin_install  # noqa: E401

# Plugin uploads get exactly the size ceiling of store pack uploads.
MAX_UPLOAD: int = pack_install.MAX_ZIP

_READ_STEP = 1024 * 1024
_FALLBACK_BRAIN = 'brain'


@dataclass
class PluginZipDeps:
    co_phien: Callable[[Request], bool]
    brain_root: Callable[[str], str]
    # Same refresh as /plugins/toggle: drop the hub route cache and rebuild that brain's index.
    after_install: Callable[[str], None]


def _refuse(status: int, vi: str, en: str, **extra) -> JSONResponse:
    return JSONResponse({'ok': False, **extra, 'error': localefmt.chu(vi, en)}, status_code=status)


def _login_required() -> JSONResponse:
    return _refuse(
        401, 'Cần đăng nhập vào Naota để cài plugin.', 'Sign in to Naota to install plugins.'
    )


def _over_limit() -> JSONResponse:
    megabytes = MAX_UPLOAD // 1024 // 1024
    return _refuse(
        413,
        f'tệp quá lớn, trần {megabytes}MB',
        f'file too large, limit {megabytes}MB',
        stage='verify',
    )


async def read_capped(file: UploadFile) -> bytes | None:
    """Pull the upload in steps and stop with None as soon as it grows past MAX_UPLOAD.

    A huge upload is therefore never kept whole in memory."""
    buffer = bytearray()
    overflow = False
    while not overflow and (piece := await file.read(_READ_STEP)):
        buffer += piece
        overflow = len(buffer) > MAX_UPLOAD
    return None if overflow else bytes(buffer)


def _build_router(deps: PluginZipDeps) -> APIRouter:
    api = APIRouter()

    @api.post('/plugins/inspect')
    async def plugins_inspect(
        request: Request, file: UploadFile = File(...), brain: str = Form('brain')
    ):
        """Check and stage the uploaded zip. Nothing in the plugins folder changes yet."""
        if not deps.co_phien(request):
            return _login_required()
        payload = await read_capped(file)
        if payload is None:
            return _over_limit()
        name = (file.filename or '').strip()
        verdict = plugin_install.inspect(
            payload, name, vault_root=deps.brain_root(brain or _FALLBACK_BRAIN)
        )
        if not (verdict.get('ok') and verdict.get('kind') == 'pack'):
            return verdict
        # It is a full store pack, so the pack inspector speaks for it and one installer applies.
        verdict = pack_install.soi(payload, name)
        verdict['kind'] = 'pack'
        return verdict

    @api.post('/plugins/install')
    async def plugins_install(req: Request):
        """Install the staged plugin whose sha256 the owner agreed to, then refresh the hub."""
        if not deps.co_phien(req):
            return _login_required()
        data = await req.json()
        result = plugin_install.install(
            str(data.get('staging_id') or ''),
            str(data.get('consent_sha256') or ''),
            replace=data.get('replace') is True,
        )
        if result.get('ok'):
            deps.after_install(str(data.get('brain') or _FALLBACK_BRAIN))
            return result
        return JSONResponse(result, status_code=400)

    return api


def register(app, deps: PluginZipDeps) -> APIRouter:
    """Mount the routes. main.py calls this at one fixed spot because route_table.json pins order."""
    mounted = _build_router(deps)
    app.include_router(mounted)
    return mounted
