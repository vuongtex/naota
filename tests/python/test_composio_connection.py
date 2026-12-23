"""A Connect key refused by Composio must send the user to the key stored in Naota.

Composio answers with a 401 that talks about AuthKit JWTs. Read literally, that looks like an
expired sign-in, so both the health check and the manual connection test reword it.
"""

import _paths

import asyncio, json  # noqa: E401

import connect_health, mcp_client, mcp_hub, mcp_store  # noqa: E401

# The 401 body exactly as Composio sends it (compact JSON, no spaces after separators).
COMPOSIO_401_BODY = {
    'error': 'Authorization required',
    'reason': (
        'Bearer token rejected: not a valid AuthKit JWT for this resource, '
        'or no matching Composio account'
    ),
}
REJECTION = 'HTTP 401: ' + json.dumps(COMPOSIO_401_BODY, separators=(',', ':'))
RECONNECT_HINT = f"{_paths.ui_label('models.connect')} hoặc {_paths.ui_label('cs.cn_reconnect')}"
KEY_PAGE = 'Connect my agent'


def composio_row():
    """A saved Composio connection whose consumer key the server is going to reject."""
    return {
        'id': 'composio-test',
        'label': 'Composio',
        'connector_id': 'composio',
        'transport': 'http',
        'url': 'https://connect.composio.dev/mcp',
        'auth': 'apikey',
        'headers': {'x-consumer-api-key': 'ck_invalid'},
        'perm': 'readonly',
    }


class RefusingPool:
    """An MCP pool where every tool listing fails with the Composio rejection."""

    async def list_tools(self, spec, fresh=False) -> None:
        raise mcp_client.McpHttpError(REJECTION)


def test_health_names_rejected_composio_consumer_key() -> None:
    report = asyncio.run(connect_health.check_one(composio_row(), RefusingPool()))
    assert (report['ok'], report['kind']) == (False, 'auth')
    text = report['message']
    assert 'consumer key' in text.lower()
    assert KEY_PAGE in text
    assert 'Naota' in text
    assert RECONNECT_HINT in text
    # The key is wrong, the session did not lapse, so no "session expired" wording here.
    assert 'Hết phiên đăng nhập' not in text


def test_connect_test_names_rejected_composio_consumer_key(monkeypatch) -> None:
    monkeypatch.setattr(mcp_client, 'pool', RefusingPool())
    monkeypatch.setattr(mcp_store, 'resolved', lambda enabled_only=False: [composio_row()])
    outcome = asyncio.run(mcp_hub.validate_connection('composio-test'))
    assert outcome['ok'] is False
    text = outcome['error']
    assert 'consumer key' in text.lower()
    assert KEY_PAGE in text
    assert RECONNECT_HINT in text


def test_catalog_uses_consumer_connect_instructions() -> None:
    catalog_file = _paths.ROOT / 'system' / 'mcp-catalog.json'
    connectors = json.loads(catalog_file.read_text(encoding='utf-8'))['connectors']
    guide = next(item for item in connectors if item['id'] == 'composio')['auth']['guide']
    assert KEY_PAGE in guide
    assert 'x-consumer-api-key' in guide
    # Consumer keys are not issued on the old platform dashboard.
    assert 'platform.composio.dev' not in guide


if __name__ == '__main__':
    import sys

    import pytest

    sys.exit(pytest.main([__file__, '-q']))
