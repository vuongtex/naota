"""Routes and the background step that keep customer data and advertising within Vietnamese law.

    POST /conversations/{conv_id}/erase-customer   delete one customer for good (Law 91/2025 art. 14)
    GET  /privacy/settings                         "delete old conversations after N days", queued ads
    POST /privacy/settings                         choose 0 (never, the default), 30, 90, 180 or 365 days

`tick()` runs from the 30-second background heartbeat: it sends advertising messages that waited for
7:00 (`promo_gate`, Decree 91/2020) and, at most every few hours, deletes conversations older than the
chosen number of days (`customer_rights.sweep_old`). Both are bounded batches, so a tick stays light.

Mounted from main.py with `register(app)`, near the end so the route table only grows at its end.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from fastapi import APIRouter, Form
from fastapi.responses import JSONResponse

import customer_rights
import inbox_agent_chat
import localefmt
import partial_send
import promo_gate


def _brain_dirs(chat: dict) -> list:
    from routes import conversations as inbox_routes

    deps = inbox_routes._DEPS
    if not deps or not deps.brain_root:
        return []
    found = []
    for brain in dict.fromkeys(inbox_routes._brains_of(chat)):
        try:
            found.append(Path(deps.brain_root(brain)))
        except Exception:  # noqa: BLE001 - one unreadable brain must not stop the erase
            continue
    return found


def _on(value) -> bool:
    return str(value or '').strip().lower() in ('1', 'true', 'yes', 'on')


async def erase_customer(conv_id: int, confirm: str = ''):
    if not _on(confirm):
        return JSONResponse(
            {
                'ok': False,
                'code': 'confirm',
                'error': localefmt.chu(
                    'Cần xác nhận trước khi xoá hẳn khách', 'Confirm before deleting the customer'
                ),
            },
            status_code=400,
        )
    await inbox_agent_chat.stop_and_wait(int(conv_id))
    result = await asyncio.to_thread(customer_rights.erase, int(conv_id), _brain_dirs)
    if result is None:
        return JSONResponse(
            {
                'ok': False,
                'code': 'not_found',
                'error': localefmt.chu('Không có cuộc chat đó', 'No such conversation'),
            },
            status_code=404,
        )
    return {'ok': True, **result}


def privacy_settings() -> dict:
    return {
        'ok': True,
        'retention_days': customer_rights.retention_days(),
        'choices': list(customer_rights.RETENTION_CHOICES),
        'ads_waiting': len(promo_gate.queued()),
    }


def save_privacy_settings(retention_days: str = ''):
    try:
        days = customer_rights.set_retention_days(retention_days)
    except ValueError:
        return JSONResponse(
            {
                'ok': False,
                'error': localefmt.chu(
                    'Chọn 30, 90, 180 hoặc 365 ngày, hoặc Không tự xoá',
                    'Pick 30, 90, 180 or 365 days, or Never',
                ),
            },
            status_code=400,
        )
    return {'ok': True, 'retention_days': days}


_MAYBE_THERE = (partial_send.YES, partial_send.UNKNOWN)


async def _send_waiting(item: dict) -> tuple:
    """Deliver one queued advertising message through the inbox's own send path. A failed item is tried
    again later, so whatever arrived, or may have, is taken out of it first."""
    from routes import conversations as inbox_routes

    conv_id = int(item['conversation_id'])
    text = str(item.get('text') or '')
    files = [Path(path) for path in item.get('files') or []]
    if not files:
        result = await inbox_routes.owner_reply(conv_id, text, via='tool', take_over=False)
        return bool(result.get('ok')), str(result.get('error') or '')
    caption = '' if len(text) > inbox_routes.MAX_CAPTION else text
    for position, path in enumerate(files):
        try:
            data = await asyncio.to_thread(path.read_bytes)
        except OSError as exc:
            return False, f'{type(exc).__name__}'
        result = await inbox_routes.owner_send_file(
            conv_id, path.name, data, caption if position == 0 else '', via='tool', take_over=False
        )
        arrived = result.get('arrived') or {}
        words_out = position == 0 and arrived.get('text') in _MAYBE_THERE
        if caption and (result.get('ok') or words_out):
            item['text'] = ''
        if result.get('ok') or arrived.get('file') in _MAYBE_THERE:
            item['files'] = [str(left) for left in files[position + 1 :]]
        if not result.get('ok'):
            done = not item.get('text') and not item.get('files')
            return done, str(result.get('error') or '')
    if text and not caption:
        result = await inbox_routes.owner_reply(conv_id, text, via='tool', take_over=False)
        return bool(result.get('ok')), str(result.get('error') or '')
    return True, ''


async def tick() -> None:
    """One heartbeat step: waiting ads whose time came, then the old-conversation sweep."""
    try:
        await promo_gate.flush_due(_send_waiting)
    except Exception as exc:  # noqa: BLE001
        print(f'[compliance] ad queue: {type(exc).__name__}: {exc}', file=sys.stderr)
    try:
        await asyncio.to_thread(customer_rights.sweep_old)
    except Exception as exc:  # noqa: BLE001
        print(f'[compliance] old chats: {type(exc).__name__}: {exc}', file=sys.stderr)


def _build_router() -> APIRouter:
    router = APIRouter()

    @router.post('/conversations/{conv_id}/erase-customer')
    async def conversations_erase_customer(conv_id: int, confirm: str = Form('')):
        """Delete one customer for good: chats, profile, files. Needs confirm=1."""
        return await erase_customer(conv_id, confirm)

    @router.get('/privacy/settings')
    async def privacy_settings_read():
        return privacy_settings()

    @router.post('/privacy/settings')
    async def privacy_settings_save(retention_days: str = Form('')):
        return save_privacy_settings(retention_days)

    return router


def register(app) -> APIRouter:
    mounted = _build_router()
    app.include_router(mounted)
    return mounted
