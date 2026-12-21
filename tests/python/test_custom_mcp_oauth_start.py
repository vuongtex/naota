"""Custom MCP connections: the OAuth start step and the OAuth callback.

If starting the sign-in fails, the reply has to report the auth mode that ends up saved.
The callback only switches a connection on when the sign-in link requested that.
"""

import _paths  # noqa: F401
import asyncio
import os
import tempfile
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-mcp-oauth-')

import main  # noqa: E402
import mcp_store  # noqa: E402

LOCAL_ORIGIN = SimpleNamespace(scheme='http', netloc='localhost:7777')


def start_request(conn_id):
    """A stand-in request carrying only what connect_oauth_start looks at."""

    async def read_body():
        return {'id': conn_id}

    return SimpleNamespace(url=LOCAL_ORIGIN, headers={}, json=read_body)


def new_oauth_connection(label, url):
    created, problem = mcp_store.add_connection(
        'custom', {'label': label, 'url': url, 'auth': 'oauth'}
    )
    assert not problem
    return created


def saved(conn_id, key):
    return mcp_store.get_connection(conn_id)[key]


async def failed_start_reports_stored_mode():
    # No token yet: the connection falls back to header auth. A token present: oauth is kept.
    for has_token, expected_auth in ((False, 'header'), (True, 'oauth')):
        conn_id = new_oauth_connection('OAuth test', 'https://mcp.example/mcp')
        refused = AsyncMock(return_value={'ok': False, 'error': 'authorization unavailable'})
        token_state = {'connected': has_token}
        with (
            patch.object(main.oauth_mcp, 'start_auth', refused),
            patch.object(main.oauth_mcp, 'status', return_value=token_state),
        ):
            reply = await main.connect_oauth_start(start_request(conn_id))
        assert reply['ok'] is False
        assert reply['auth'] == expected_auth, reply
        assert saved(conn_id, 'auth') == expected_auth


async def finish_sign_in(callback_result, notify_owner, more_patches=()):
    """Run connect_oauth_callback with the token exchange and every side effect faked."""
    with (
        patch.object(main.oauth_mcp, 'handle_callback', AsyncMock(return_value=callback_result)),
        patch.object(main.connect_health, 'check_by_id', AsyncMock(return_value={})),
        patch.object(main, '_write_codex_profile', lambda: None),
        patch.object(main, '_notify_owner', notify_owner),
    ):
        for extra in more_patches:
            extra.start()
        try:
            await main.connect_oauth_callback(state='s', code='c', error='', error_description='')
        finally:
            for extra in more_patches:
                extra.stop()


async def callback_enables_only_when_asked():
    """A link handed out in chat keeps the connection off until the sign-in completes; then the
    callback enables it and tells that same chat."""
    conn_id = new_oauth_connection('Chat sign-in', 'https://mcp.example/a')
    mcp_store.update_connection(conn_id, {'enabled': False})
    notify_owner = AsyncMock()
    validation_ok = patch.object(
        main.mcp_hub, 'validate_connection', AsyncMock(return_value={'ok': True, 'tools': 3})
    )
    after_sign_in = {'enable': True, 'chat': 'web:abc', 'brain': '/tmp/brain'}
    await finish_sign_in(
        {'ok': True, 'conn_id': conn_id, 'after': after_sign_in, 'first_auth': False},
        notify_owner,
        more_patches=(validation_ok,),
    )
    assert saved(conn_id, 'enabled') is True
    assert (
        notify_owner.await_count == 1 and notify_owner.await_args.args[0] == 'web:abc'
    ), notify_owner.await_args

    # Without an `after` block, a connection the owner switched off is left off on re-sign-in.
    mcp_store.update_connection(conn_id, {'enabled': False})
    notify_owner.reset_mock()
    await finish_sign_in({'ok': True, 'conn_id': conn_id, 'first_auth': False}, notify_owner)
    assert saved(conn_id, 'enabled') is False
    assert notify_owner.await_count == 0


asyncio.run(failed_start_reports_stored_mode())
asyncio.run(callback_enables_only_when_asked())
print('OK - OAuth failure reports the persisted auth mode')
