"""Pointing the OpenAI-compatible provider at a new base URL must not send the saved key along.

The story: connect to one endpoint with a key, then move to another endpoint and leave the key
field blank. That stored key was handed over for the first host only, so the probe sent to the
second host carries no real key. An endpoint that turns the probe away counts as a failed
connect and leaves the last working settings untouched.
"""

import _paths  # noqa: F401
import asyncio
import contextlib
import os
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-oc-connect-')

import config  # noqa: E402
import main  # noqa: E402

FIRST_BASE = 'https://first.example/v1'
SECOND_BASE = 'https://second.example/v1'
REJECTED_BASE = 'https://rejected.example/v1'
MODEL_LIST = {'data': [{'id': 'test-model'}]}

# Every probe the fake client saw, as (url, Authorization header), oldest first.
seen_probes = []


async def answer_probe(url, headers):
    """The fake GET: remember the call, refuse anything aimed at the 'rejected' host."""
    seen_probes.append((url, headers.get('Authorization')))
    status = 401 if 'rejected.example' in url else 200
    return SimpleNamespace(status_code=status, json=lambda: MODEL_LIST)


@contextlib.asynccontextmanager
async def fake_async_client(**_options):
    """Stands in for httpx.AsyncClient, which the route opens with `async with`."""
    yield SimpleNamespace(get=answer_probe)


def json_request(payload):
    """The route only awaits request.json(), so that is the one thing the stand-in offers."""

    async def give_payload():
        return payload

    return SimpleNamespace(json=give_payload)


async def connect(base, key):
    reply = await main.openai_compat_connect(json_request({'base': base, 'key': key}))
    return reply['ok']


async def scenario():
    with patch('httpx.AsyncClient', fake_async_client):
        assert await connect(FIRST_BASE, 'private-key')
        # Two tries in a row at the new endpoint with a blank key field: neither one may pick
        # the old key back up.
        assert await connect(SECOND_BASE, '')
        assert await connect(SECOND_BASE, '')
        assert not await connect(REJECTED_BASE, 'new-key')

    first_probe, second_probe, repeat_probe = seen_probes[:3]
    assert first_probe == ('https://first.example/v1/models', 'Bearer private-key')
    assert second_probe == ('https://second.example/v1/models', 'Bearer none'), second_probe
    assert repeat_probe == ('https://second.example/v1/models', 'Bearer none')

    # The turned-away attempt has to leave the last good settings where they were.
    saved_model = config.read_settings()['model']
    assert saved_model['openai_compat_base'] == 'https://second.example/v1'
    assert saved_model['openai_compat_key'] == '', 'Old key remained attached to the new endpoint'


asyncio.run(scenario())
print('OK - key stays bound to its original endpoint')
