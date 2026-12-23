"""Connects the custom API card (custom_api.py) and its API map (api_map/) to the app's own stores.

Neither unit imports anything of the app. This file is the single place that knows both of them:
the connector asks the map how the key is sent and which operations exist, and the map borrows
the connector's rules about where a key may travel. It is imported on first use, because most
installs never build a custom API card.

`list_tools` and `call` are what mcp_client expects of a module behind the internal transport.
"""

from __future__ import annotations

import code_mode
import config
import custom_api
import fastyaml
import localefmt
import mcp_catalog
import mcp_store
import oauth_mcp
import result_shaping
from api_map import ApiMap, Deps

# Used only to list what must be hidden: a "user:password" key may also be quoted in Basic form.
_BASIC_STYLE = 'Authorization: Basic {key}'

# Tests put an httpx transport here; None is the real network. The connector has its own socket
# for that, custom_api.set_transport().
map_transport = None


def _pick(vi: str, en: str) -> str:
    return localefmt.chu(vi, en)


def is_custom_api(conn_id) -> bool:
    """True for a connection built with the custom API card (catalog `internal` http_api)."""
    saved = mcp_store.get_connection(str(conn_id or '').strip())
    return bool(saved) and mcp_catalog.is_api_gateway(mcp_catalog.get(saved.get('connector_id')))


# ---- What the map borrows from the connector, in the shapes api_map.Deps asks for ----


def _base_or_problem(fields: dict) -> tuple:
    try:
        return (*custom_api.resolve_base(fields, _pick), '')
    except custom_api.CustomApiError as refusal:
        return '', None, str(refusal)


def _origin_or_none(url: str):
    origin = custom_api.origin_of(url)
    return origin if origin[0] and origin[1] else None


def _key_or_problem(fields: dict) -> tuple:
    try:
        placed = custom_api.key_placement(fields, _pick)
    except custom_api.CustomApiError as refusal:
        return {}, {}, [], str(refusal)
    return placed.headers, placed.params, placed.secrets, ''


maps = ApiMap(
    Deps(
        data_dir=config.STATE_DIR,
        pick=_pick,
        get_fields=lambda conn_id: mcp_store.connection_secrets(conn_id),
        connection_exists=lambda conn_id: mcp_store.get_connection(conn_id) is not None,
        is_custom_api=is_custom_api,
        is_public_url=lambda url: oauth_mcp._public_https_url(url),
        load_yaml=fastyaml.safe_load,
        resolve_base=_base_or_problem,
        origin_of=_origin_or_none,
        auth_parts=_key_or_problem,
        extra_headers=custom_api.extra_headers,
        secrets=lambda fields: custom_api.secret_values(fields, _BASIC_STYLE),
        mask=custom_api.redact,
        valid_header=custom_api.is_header_name,
        transport=lambda: map_transport,
    )
)


def _with_plain_host(conn_id: str, answer: dict) -> dict:
    """The account menu names the machine that gets the key without its port, as it always has."""
    if answer.get('ok'):
        fields = mcp_store.connection_secrets(conn_id) or {}
        answer['host'] = custom_api.origin_of(fields.get('base_url') or '')[1]
    return answer


def map_status(conn_id: str) -> dict:
    """GET /connect/api-map. Reads files: run it in a thread."""
    return _with_plain_host(conn_id, maps.route_status(conn_id))


async def refresh_map(conn_id: str) -> dict:
    """POST /connect/api-map/refresh."""
    return _with_plain_host(conn_id, await maps.route_refresh(conn_id))


# ---- The connector ----

_connector = custom_api.CustomApi(
    custom_api.Wiring(
        pick=_pick,
        reader_is_code=lambda: result_shaping.who_reads() == result_shaping.FOLLOW_UP,
        code_char_limit=lambda: code_mode.CALL_RESULT_MAX,
        schema=custom_api.SchemaHooks(
            auth_style=maps.auth_style,
            count=maps.count,
            search=maps.search,
            detail=maps.find,
            mark_verified=maps.mark_verified,
        ),
    )
)


def _connection(spec) -> custom_api.Connection:
    spec = spec or {}
    return custom_api.Connection(
        fields=spec.get('secrets') or {},
        connection_id=str(spec.get('key') or '') or None,
        tool_prefix=str(spec.get('namespace') or ''),
    )


async def list_tools(spec) -> list:
    return await _connector.list_tools(_connection(spec))


async def call(tool, arguments, spec) -> str:
    return await _connector.call_tool(tool, arguments, _connection(spec))
