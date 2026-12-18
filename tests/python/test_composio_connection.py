"""Composio Connect key failures must point to the Naota-side credential."""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import json

import connect_health
import mcp_client
import mcp_hub
import mcp_store


turned_down = (
    'HTTP 401: {"error":"Authorization required","reason":'
    '"Bearer token rejected: not a valid AuthKit JWT for this resource, '
    'or no matching Composio account"}'
)


def _composio_fn():
    return {
        'id': 'composio-test',
        'connector_id': 'composio',
        'label': 'Composio',
        'auth': 'apikey',
        'transport': 'http',
        'url': 'https://connect.composio.dev/mcp',
        'headers': {'x-consumer-api-key': 'ck_invalid'},
        'perm': 'readonly',
    }


class _RejectedPool:
    async def list_tools(self, spec, fresh=False) -> None:
        raise mcp_client.McpHttpError(turned_down)


def test_vitality_labels_turned_down_composio_reader_field() -> None:
    entry_rec = asyncio.run(connect_health.check_one(_composio_fn(), _RejectedPool()))
    assert entry_rec['ok'] is False and entry_rec['kind'] == 'auth'
    assert 'consumer key' in entry_rec['message'].lower()
    assert 'Connect my agent' in entry_rec['message']
    assert 'Naota' in entry_rec['message']
    assert 'Kết nối hoặc Kết nối lại' in entry_rec['message']
    assert 'Hết phiên đăng nhập' not in entry_rec['message']


def test_attach_test_labels_turned_down_composio_reader_field(monkeypatch) -> None:
    monkeypatch.setattr(mcp_store, 'resolved', lambda enabled_only=False: [_composio_fn()])
    monkeypatch.setattr(mcp_client, 'pool', _RejectedPool())
    outcome = asyncio.run(mcp_hub.validate_connection('composio-test'))
    assert outcome['ok'] is False
    assert 'consumer key' in outcome['error'].lower()
    assert 'Connect my agent' in outcome['error']
    assert 'Kết nối hoặc Kết nối lại' in outcome['error']


def test_directory_list_uses_reader_attach_instructions() -> None:
    directory_list = json.loads((ROOT / 'system' / 'mcp-catalog.json').read_text(encoding='utf-8'))
    composio = next(ch for ch in directory_list['connectors'] if ch['id'] == 'composio')
    manual = composio['auth']['guide']
    assert 'Connect my agent' in manual
    assert 'x-consumer-api-key' in manual
    assert 'platform.composio.dev' not in manual


if __name__ == '__main__':
    import sys

    import pytest

    raise SystemExit(pytest.main([__file__, '-q']))
