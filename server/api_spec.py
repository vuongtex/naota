"""Flatten a published API description (OpenAPI 3, Swagger 2, Postman 2.x) into API map rows.

The custom API connector (`http-api`, see http_api_mcp.py) gives every engine exactly one tool,
`api_request`. Without a list of endpoints the model would be guessing paths, so this module reads
the description the API already publishes and turns it into rows that api_map.py keeps per
connection and that `api_search` searches. A row looks like:

    {"method": "GET", "path": "/orders/{id}", "operation_id": "getOrder", "summary": "Get one order",
     "tags": ["orders"], "params": [{"name", "in", "required", "type", "description"}],
     "body": {...} or None, "source": "openapi", "verified": False}

What tests/python/test_api_map.py (section A) holds this module to:
- `path` is relative to the connection's base URL and is never doubled ("/v1/v1/orders"),
  whichever server the description names. A path outside the base path turns into an absolute
  URL on the base host, which api_request accepts.
- A huge description keeps no more than MAX_OPERATIONS rows and says it was cut. A `$ref` that
  loops or nests too deeply is cut short rather than recursing until Python gives up. Only local
  refs ("#/...") are followed, and a ref never causes a download.
- An auth hint is given only when exactly one supported scheme is declared; otherwise there is a
  note and no style.
- `fetch_spec` sends the key and the extra headers only to the base URL's own origin, never to a
  separate documentation host."""

import contextlib
import json
import re
from asyncio import to_thread, wait_for
from dataclasses import dataclass
from itertools import islice
from time import monotonic
from urllib.parse import (
    parse_qsl,
    quote,
    quote_plus,
    unquote,
    urlencode,
    urljoin,
    urlsplit,
    urlunsplit,
)

import httpx

import fastyaml
import http_api_mcp
import localefmt
import oauth_mcp

# Size limits. With YAML aliases a few kilobytes can repeat one big node thousands of times, so
# several of these measure work done while reading instead of the size of the input.
MAX_SPEC_BYTES = 10_000_000  # a larger description is never downloaded
MAX_OPERATIONS = 5000  # rows kept from a single description
DESC_CHARS = 300  # length of any summary or field description that is kept
BODY_DEPTH = 3  # request body schema levels kept below the root
REF_DEPTH = 12  # $ref hops followed along a single chain
BODY_NODES = 300  # schema nodes per body, so one endpoint stays readable
MAX_ENUM = 20  # enum values kept per field
MAX_TAGS = 5  # tags kept per operation
MAX_PARAMS = 100  # parameters kept per operation
LIST_SCANNED = 300  # entries examined in any one list (parameters, headers, enum values...)
TEXT_SCANNED = 4000  # characters of a string examined before it is cut
# Serialized size of every operation of one description; the stored map keeps 8 MB of that.
PARSE_BYTES = 16_000_000
PM_VISITS = 50_000  # Postman items and folders walked
PM_BODY_CHARS = 20_000_000  # total raw Postman request body text parsed as JSON
PROBE_PATHS = (
    '/openapi.json',
    '/openapi.yaml',
    '/swagger.json',
    '/v3/api-docs',
    '/api-docs',
    '/swagger/v1/swagger.json',
)
FETCH_TIMEOUT = 30.0  # seconds httpx allows per request phase
FETCH_BUDGET_S = 90.0  # seconds for every probe together
MAX_REDIRECTS = 5  # hops followed by hand per candidate URL

_HTTP_METHODS = ('get', 'put', 'post', 'delete', 'options', 'head', 'patch')
_PARAM_IN = ('query', 'path', 'header')
_SCHEME_RE = re.compile(r'^[A-Za-z][A-Za-z0-9+.-]*://')
_QUERY_NAME = re.compile(r'^[A-Za-z0-9_.\-\[\]]+$')
_TEMPLATE_VAR = re.compile(r'\{([^{}/]+)\}')
_POSTMAN_VAR = re.compile(r'\{\{([^{}]+)\}\}')
NOTE_SEVERAL = 'several auth schemes declared'
NOTE_PACK = 'needs a ready-made pack (token exchange)'
NOTE_UNSUPPORTED = 'unsupported auth scheme'

_JSON_TYPE = 'application/json'
_FORM_TYPE = 'application/x-www-form-urlencoded'
_MULTIPART_TYPE = 'multipart/form-data'
_BEARER_STYLE = 'Authorization: Bearer {key}'
_BASIC_STYLE = 'Authorization: Basic {key}'
_ACCEPT = 'application/json, application/yaml, text/yaml;q=0.9, */*;q=0.5'


class SpecError(ValueError):
    """The text or document is not an OpenAPI 3, Swagger 2 or Postman 2.x file."""


# --------------------------------------------------------------------------------------------
# Readers that assume nothing about the document's shape
# --------------------------------------------------------------------------------------------
def _text_of(value) -> str:
    """A scalar as text and "" for everything else.

    str() of a list or map repeated through YAML aliases would write out every repetition."""
    if isinstance(value, (bool, int, float)):
        return str(value)
    return value if isinstance(value, str) else ''


def _first(value, count=LIST_SCANNED) -> list:
    """The first entries of a list, [] for anything else (an aliased list is read anew each time)."""
    return value[:count] if isinstance(value, list) else []


def _short(value, limit=DESC_CHARS) -> str:
    """Text with whitespace collapsed, cut to `limit` characters and ending "..." when longer."""
    if isinstance(value, dict):  # Postman may give a description as {"content": ...}
        value = value.get('content')
    if not isinstance(value, str):
        return ''
    # Thousands of operations can share one text, so only its head is ever examined.
    flat = ' '.join(value[:TEXT_SCANNED].split())
    too_long = len(value) > TEXT_SCANNED or len(flat) > limit
    return flat[: limit - 3].rstrip() + '...' if too_long else flat


def _scalars(values) -> list:
    plain = (bool, float, int, str)
    return [value for value in _first(values) if value is None or isinstance(value, plain)][
        :MAX_ENUM
    ]


def _hint(style: str = '', note: str = '') -> dict:
    return {'style': style, 'note': note}


_PARAM_KEYS = ('name', 'in', 'required', 'type', 'description')


def _param_row(name: str, where: str, required: bool, kind: str = '', about: str = '') -> dict:
    return dict(zip(_PARAM_KEYS, (name[:100], where, required, kind, about)))


# --------------------------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------------------------
def _json_or_yaml(body: str):
    with contextlib.suppress(ValueError, RecursionError):
        return json.loads(body)
    try:
        return fastyaml.safe_load(body)
    except Exception as exc:  # YAML errors, and RecursionError on absurd nesting
        raise SpecError(f'neither JSON nor YAML ({type(exc).__name__})') from None


def load_text(text: str) -> dict:
    """JSON first, YAML second. An HTML page or anything but an object raises SpecError."""
    body = str(text or '').lstrip('\ufeff').strip()
    if not body or body.startswith('<'):
        raise SpecError('not a JSON or YAML document')
    parsed = _json_or_yaml(body)
    if not isinstance(parsed, dict):
        raise SpecError('the document is not an object')
    return parsed


def _no_key(_key):
    return None


def _detect_kind(doc) -> str:
    field = doc.get if isinstance(doc, dict) else _no_key
    if _text_of(field('openapi')).startswith('3'):
        return 'openapi3'
    if _text_of(field('swagger')) == '2.0':
        return 'swagger2'
    info = field('info')
    schema = _text_of(info.get('schema')).lower() if isinstance(info, dict) else ''
    return 'postman' if 'postman' in schema and isinstance(field('item'), list) else ''


# --------------------------------------------------------------------------------------------
# Paths and servers
# --------------------------------------------------------------------------------------------
def normalize_path(server_url: str, op_path: str, base_url: str) -> str:
    """The operation's path relative to the connection's base URL.

    The base URL's host always wins: the owner typed it, and a description often names the
    production host while the owner works against a sandbox, so only the server's PATH counts.
    When server path plus operation path sits under the base path, the base path is stripped
    ("/v1" + "/orders" under ".../v1" gives "/orders"); otherwise the result is an absolute URL on
    the base host. With no declared server the operation path is used unchanged."""
    base = urlsplit(str(base_url or ''))
    base_prefix = base.path.rstrip('/')
    server = str(server_url or '').strip()
    server_prefix = urlsplit(server).path if _SCHEME_RE.match(server) else server.split('?', 1)[0]
    operation = '/' + str(op_path or '').strip().lstrip('/')
    joined = server_prefix.rstrip('/') + operation
    joined = joined if joined.startswith('/') else '/' + joined
    if not base_prefix:
        return joined
    if joined == base_prefix:
        return '/'
    if joined.startswith(base_prefix + '/'):
        return joined[len(base_prefix) :]
    return f'{base.scheme}://{base.netloc}{joined}' if server else operation


def _hostname(url) -> str:
    with contextlib.suppress(ValueError):
        if _SCHEME_RE.match(url):
            return (urlsplit(url).hostname or '').lower()
    return ''


def _apply_server_variables(url: str, variables) -> str:
    """Put each variable's default in place of {name}; unknown names stay as they are."""

    def fill(found):
        spec = variables.get(found.group(1))
        default = spec.get('default') if isinstance(spec, dict) else None
        return str(default) if isinstance(default, (str, int, float)) else found.group(0)

    return _TEMPLATE_VAR.sub(fill, url) if isinstance(variables, dict) else url


def _pick_server(servers, base_url) -> str:
    """The declared server on the base URL's host, else the first declared (only its path counts)."""
    listed = [
        _apply_server_variables(entry['url'].strip(), entry.get('variables'))
        for entry in _first(servers, 50)
        if isinstance(entry, dict) and isinstance(entry.get('url'), str)
    ]
    host = _hostname(str(base_url or '')) if listed else ''
    fallback = listed[0] if listed else ''
    return next((url for url in listed if host and _hostname(url) == host), fallback)


# --------------------------------------------------------------------------------------------
# $ref resolution and schemas
# --------------------------------------------------------------------------------------------
_ABSENT = object()


def _child(node, key: str):
    if isinstance(node, dict):
        return node.get(key, _ABSENT)
    if isinstance(node, list) and key.isdigit() and int(key) < len(node):
        return node[int(key)]
    return _ABSENT


class _RefIndex:
    """Resolves local JSON pointers ("#/components/schemas/Order") within one document."""

    def __init__(self, root):
        self.root = root

    def find(self, ref):
        if not isinstance(ref, str) or not ref.startswith('#/'):
            return None
        current = self.root
        for token in ref[2:].split('/'):
            current = _child(current, unquote(token).replace('~1', '/').replace('~0', '~'))
            if current is _ABSENT:
                return None
        return current


def _short_ref(ref) -> str:
    return str(ref).rsplit('/', 1)[-1][:80]


def _resolve(index, node, trail=()):
    """Follow a $ref chain and give (node, refs walked so far).

    A loop, a dangling ref or a chain that runs too long becomes {"$ref": "<name>"}."""
    hops = 0
    while isinstance(node, dict) and isinstance(node.get('$ref'), str):
        ref = node['$ref']
        target = index.find(ref) if hops < REF_DEPTH and ref not in trail else None
        if target is None:
            return {'$ref': _short_ref(ref)}, trail
        node, trail, hops = target, (*trail, ref), hops + 1
    return node, trail


@dataclass
class _NodeBudget:
    """Schema nodes one body may still produce."""

    left: int = BODY_NODES


@dataclass
class _ParseAllowance:
    """Work a single description may cost over all its operations (limits at the top)."""

    bytes_left: int = PARSE_BYTES
    visits_left: int = PM_VISITS
    body_chars_left: int = PM_BODY_CHARS
    truncated: bool = False


def _schema_head(node: dict) -> dict:
    """The scalar facts of a schema node: type, format, description and enum."""
    head = {}
    kind = node.get('type')
    if isinstance(kind, str):
        head['type'] = kind
    elif isinstance(kind, list):
        head['type'] = [_text_of(each) for each in kind[:5]]
    if isinstance(node.get('format'), str):
        head['format'] = node['format'][:40]
    about = _short(node.get('description'))
    if about:
        head['description'] = about
    if isinstance(node.get('enum'), list):
        head['enum'] = _scalars(node['enum'])
    return head


def _compact_schema(index, node, depth, budget, trail=()):
    """A small copy of a JSON schema keeping type, format, description, enum, properties,
    required, items, oneOf and anyOf."""
    node, trail = _resolve(index, node, trail)
    if not isinstance(node, dict):
        return {}
    if set(node) == {'$ref'}:
        return {'$ref': node['$ref']}
    budget.left -= 1
    out = _schema_head(node)
    if depth >= BODY_DEPTH or budget.left <= 0:
        return out

    # Members of allOf lend their properties, required names and type as if written inline.
    parts = [node]
    if isinstance(node.get('allOf'), list):
        merged = (_resolve(index, member, trail)[0] for member in node['allOf'][:10])
        parts += [member for member in merged if isinstance(member, dict)]
    props, needed = {}, []
    for part in parts:
        fields = part.get('properties')
        for name, sub in islice(fields.items(), BODY_NODES) if isinstance(fields, dict) else ():
            if budget.left <= 0:
                break
            if str(name) not in props:
                props[str(name)[:100]] = _compact_schema(index, sub, depth + 1, budget, trail)
        if isinstance(part.get('required'), list):
            needed += [name for name in _first(part['required']) if isinstance(name, str)]
        if 'type' not in out and isinstance(part.get('type'), str):
            out['type'] = part['type']
    if props:
        out['properties'] = props
    unique_needed = list(dict.fromkeys(needed))[:50]
    if unique_needed:
        out['required'] = unique_needed
    if 'items' in node and budget.left > 0:
        out['items'] = _compact_schema(index, node['items'], depth + 1, budget, trail)
    for word in ('oneOf', 'anyOf'):
        options = node.get(word)
        if isinstance(options, list) and budget.left > 0:
            out[word] = [_compact_schema(index, o, depth + 1, budget, trail) for o in options[:5]]
    return out


# Checked in this order: a bool is an int to Python, so it has to come first.
_EXAMPLE_KINDS = ((bool, 'boolean'), ((int, float), 'number'), (str, 'string'))


def _guess_schema(value, depth, budget):
    """A schema inferred from an example value (Postman request bodies)."""
    budget.left -= 1
    for types, label in _EXAMPLE_KINDS:
        if isinstance(value, types):
            return {'type': label}
    if isinstance(value, list):
        shape = {'type': 'array'}
        if value and depth < BODY_DEPTH and budget.left > 0:
            shape['items'] = _guess_schema(value[0], depth + 1, budget)
        return shape
    if not isinstance(value, dict):
        return {}
    shape = {'type': 'object'}
    if depth < BODY_DEPTH:
        props = {}
        for key, item in value.items():
            if budget.left <= 0:
                break
            props[str(key)[:100]] = _guess_schema(item, depth + 1, budget)
        shape['properties'] = props
    return shape


# --------------------------------------------------------------------------------------------
# Auth hint
# --------------------------------------------------------------------------------------------
_HTTP_STYLES = {'bearer': _BEARER_STYLE, 'basic': _BASIC_STYLE}


def _api_key_style(name: str, location: str) -> dict:
    if location == 'header' and http_api_mcp._HEADER_NAME.match(name):
        return _hint(f'{name}: {{key}}')
    if location == 'query' and _QUERY_NAME.match(name):
        return _hint(f'?{name}={{key}}')
    return _hint(note=NOTE_UNSUPPORTED)


def _style_for(scheme) -> dict:
    kind = _text_of(scheme.get('type')).lower() if isinstance(scheme, dict) else ''
    if kind == 'apikey':
        return _api_key_style(
            _text_of(scheme.get('name')).strip(), _text_of(scheme.get('in')).lower()
        )
    if kind == 'http':
        flavour = _text_of(scheme.get('scheme')).lower()
        return (
            _hint(_HTTP_STYLES[flavour])
            if flavour in _HTTP_STYLES
            else _hint(note=NOTE_UNSUPPORTED)
        )
    if kind == 'basic':  # how Swagger 2 spells it
        return _hint(_BASIC_STYLE)
    return _hint(note=NOTE_PACK if kind in ('oauth2', 'openidconnect') else NOTE_UNSUPPORTED)


def _auth_from_schemes(index, schemes) -> dict:
    found = []
    if isinstance(schemes, dict):
        resolved = (_resolve(index, entry)[0] for entry in islice(schemes.values(), 20))
        found = [scheme for scheme in resolved if isinstance(scheme, dict)]
    if len(found) == 1:
        return _style_for(found[0])
    return _hint(note=NOTE_SEVERAL if found else '')


def _postman_auth(auth) -> dict:
    kind = _text_of(auth.get('type')).lower() if isinstance(auth, dict) else ''
    if kind in ('', 'noauth'):
        return _hint()
    if kind in _HTTP_STYLES:
        return _hint(_HTTP_STYLES[kind])
    if kind == 'apikey':
        pairs = {
            _text_of(entry.get('key')): entry.get('value')
            for entry in _first(auth.get('apikey'))
            if isinstance(entry, dict)
        }
        return _style_for(
            {'type': 'apiKey', 'name': pairs.get('key'), 'in': pairs.get('in') or 'header'}
        )
    return _hint(note=NOTE_PACK if kind in ('oauth2', 'oauth1') else NOTE_UNSUPPORTED)


def _auth_params(auth) -> set:
    """(name, location) pairs the server fills in by itself, so the model is never asked for them."""
    style = auth.get('style') or ''
    taken = {('authorization', 'header')}
    in_query = re.fullmatch(r'\?([^=]+)=\{key\}', style)
    if in_query:
        taken.add((in_query.group(1).lower(), 'query'))
    elif ':' in style:
        taken.add((style.split(':', 1)[0].strip().lower(), 'header'))
    return taken


# --------------------------------------------------------------------------------------------
# OpenAPI 3 and Swagger 2
# --------------------------------------------------------------------------------------------
def _one_param(index, raw, kind, skip):
    """((name, location), row) for one declared parameter, or None when it is left out."""
    param, _ = _resolve(index, raw)
    if not isinstance(param, dict):
        return None
    name = param.get('name')
    where = _text_of(param.get('in')).lower()
    if not isinstance(name, str) or where not in _PARAM_IN or (name.lower(), where) in skip:
        return None
    holder = param if kind == 'swagger2' else _resolve(index, param.get('schema'))[0]
    holder = holder if isinstance(holder, dict) else {}
    value_type = holder.get('type')
    options = holder.get('enum')
    about = _short(param.get('description'))
    if isinstance(options, list) and options:
        listed = ', '.join(str(option) for option in _scalars(options))
        about = _short((about + ' ' if about else '') + f'One of: {listed}')
    row = _param_row(
        name,
        where,
        bool(param.get('required')) or where == 'path',
        value_type if isinstance(value_type, str) else '',
        about,
    )
    return (name, where), row


def _collect_params(index, entries, kind, skip) -> dict:
    """Parameters keyed by (name, location), MAX_PARAMS of them at most."""
    rows = {}
    for raw in _first(entries):
        if len(rows) >= MAX_PARAMS:
            break
        picked = _one_param(index, raw, kind, skip)
        if picked:
            rows[picked[0]] = picked[1]
    return rows


def _openapi3_body(index, request_body):
    body, trail = _resolve(index, request_body)
    content = body.get('content') if isinstance(body, dict) else None
    if not isinstance(content, dict) or not content:
        return None
    media_types = list(islice(content, 20))
    chosen = next((m for m in media_types if 'json' in _text_of(m).lower()), media_types[0])
    media = content.get(chosen)
    described = {
        'content_type': _text_of(chosen)[:80],
        'schema': _compact_schema(
            index, media.get('schema') if isinstance(media, dict) else None, 0, _NodeBudget(), trail
        ),
    }
    if body.get('required'):
        described['required'] = True
    return described


def _swagger2_body(index, entries):
    """In Swagger 2 a body comes from an `in: body` parameter, failing that from formData ones."""
    whole, form = None, {}
    for raw in entries:
        param, _ = _resolve(index, raw)
        where = _text_of(param.get('in')).lower() if isinstance(param, dict) else None
        if where == 'body':
            schema = _compact_schema(index, param.get('schema'), 0, _NodeBudget())
            whole = {'content_type': _JSON_TYPE, 'schema': schema}
        elif where == 'formdata' and isinstance(param.get('name'), str) and len(form) < MAX_PARAMS:
            declared = param.get('type')
            form[param['name'][:100]] = {
                'type': declared if isinstance(declared, str) else '',
                'description': _short(param.get('description')),
                'required': bool(param.get('required')),
            }
    if whole:
        return whole
    if form:
        with_file = any(field['type'] == 'file' for field in form.values())
        return {
            'content_type': _MULTIPART_TYPE if with_file else _FORM_TYPE,
            'schema': {'type': 'object', 'properties': form},
        }
    return None


def _swagger2_server(doc) -> str:
    host = _text_of(doc.get('host')).strip()
    base_path = _text_of(doc.get('basePath'))
    if not host:
        return base_path
    scheme = (_first(doc.get('schemes'), 1) or ['https'])[0]
    return f'{_text_of(scheme) or "https"}://{host}{base_path}'


def _operation_tags(op) -> list:
    tags = [
        str(tag)[:60] for tag in _first(op.get('tags'), MAX_TAGS * 4) if isinstance(tag, (str, int))
    ]
    return tags[:MAX_TAGS]


def _item_ops(index, item, raw_path, server, base_url, kind, skip):
    """The rows of one path item, one per HTTP method it declares."""
    own_servers = item.get('servers')
    if kind == 'openapi3' and isinstance(own_servers, list) and own_servers:
        server = _pick_server(own_servers, base_url)
    shared = _collect_params(index, item.get('parameters'), kind, skip)
    for verb in _HTTP_METHODS:
        op = item.get(verb)
        if not isinstance(op, dict):
            continue
        params = shared | _collect_params(index, op.get('parameters'), kind, skip)
        if kind == 'swagger2':
            # Path-level parameters come first so the operation's own body parameter wins.
            listed = _first(item.get('parameters')) + _first(op.get('parameters'))
            body = _swagger2_body(index, listed)
        else:
            body = _openapi3_body(index, op.get('requestBody'))
        first_line = _text_of(op.get('description'))[:TEXT_SCANNED].strip().split('\n', 1)[0]
        yield {
            'method': verb.upper(),
            'path': normalize_path(server, raw_path, base_url),
            'operation_id': _text_of(op.get('operationId'))[:120],
            'summary': _short(op.get('summary')) or _short(first_line),
            'tags': _operation_tags(op),
            'params': list(params.values())[:MAX_PARAMS],
            'body': body,
            'source': 'openapi',
            'verified': False,
        }


def _openapi_ops(doc, base_url, kind, skip):
    index = _RefIndex(doc)
    if kind == 'swagger2':
        server = _swagger2_server(doc)
    else:
        server = _pick_server(doc.get('servers'), base_url)
    paths = doc.get('paths')
    for raw_path, item in paths.items() if isinstance(paths, dict) else ():
        item, _ = _resolve(index, item)
        if isinstance(item, dict) and isinstance(raw_path, str):
            yield from _item_ops(index, item, raw_path, server, base_url, kind, skip)


# --------------------------------------------------------------------------------------------
# Postman
# --------------------------------------------------------------------------------------------
def _postman_segment(segment) -> str:
    """A path segment with Postman variables changed into {name} placeholders."""
    text = _text_of(segment.get('value') if isinstance(segment, dict) else segment)
    if text.startswith(':') and len(text) > 1:
        return '{%s}' % text[1:]
    return _POSTMAN_VAR.sub(r'{\1}', text)


def _joined_path(segments) -> str:
    return '/' + '/'.join(filter(None, map(_postman_segment, segments)))


def _pm_url_object(url: dict):
    path = url['path']
    segments = _first(path, 100) if isinstance(path, list) else path[:TEXT_SCANNED].split('/')
    host = url.get('host')
    if isinstance(host, list):
        host = '.'.join(_text_of(label) for label in _first(host, 20))
    else:
        host = _text_of(host)
    protocol = _text_of(url.get('protocol')) or 'https'
    server = f'{protocol}://{host}' if host and '{{' not in host else ''
    query = [
        entry.get('key')
        for entry in _first(url.get('query'))
        if isinstance(entry, dict) and not entry.get('disabled')
    ]
    return server, _joined_path(segments), query


def _pm_url_raw(raw):
    text = _text_of(raw)[:TEXT_SCANNED].strip().split('#', 1)[0]
    address, _, query_string = text.partition('?')
    query = [piece.split('=', 1)[0] for piece in query_string.split('&') if piece]
    server = ''
    if address.startswith('{{'):
        # "{{baseUrl}}/orders": the variable stands in for the server.
        end = address.find('}}')
        address = '' if end < 0 else address[end + 2 :]
    elif _SCHEME_RE.match(address):
        split = urlsplit(address)
        server, address = f'{split.scheme}://{split.netloc}', split.path
    elif address and not address.startswith('/'):
        host, _, address = address.partition('/')
        server = 'https://' + host
    return server, _joined_path(address.split('/')), query


def _pm_url(url):
    """(server URL, path, query names) of a Postman url given as an object or a raw string."""
    if isinstance(url, dict) and isinstance(url.get('path'), (list, str)):
        return _pm_url_object(url)
    return _pm_url_raw(url.get('raw') if isinstance(url, dict) else url)


def _raw_body(raw: str, allowance):
    allowance.body_chars_left -= len(raw)
    sample = {'content_type': 'text/plain', 'example': _short(raw)}
    if allowance.body_chars_left < 0:
        # Plenty of bodies were parsed already: keep just the opening as an example.
        return sample
    value = _ABSENT
    with contextlib.suppress(ValueError, RecursionError):
        value = json.loads(_POSTMAN_VAR.sub('0', raw))
    if value is _ABSENT:
        return sample
    return {'content_type': _JSON_TYPE, 'schema': _guess_schema(value, 0, _NodeBudget())}


def _postman_body(body, allowance):
    mode = _text_of(body.get('mode')) if isinstance(body, dict) else ''
    raw = body.get('raw') if isinstance(body, dict) else None
    if mode == 'raw' and isinstance(raw, str) and raw[:TEXT_SCANNED].strip():
        return _raw_body(raw, allowance)
    if mode not in ('urlencoded', 'formdata') or not isinstance(body.get(mode), list):
        return None
    fields = {}
    for entry in _first(body[mode]):
        key = _text_of(entry.get('key')) if isinstance(entry, dict) else ''
        if key and not entry.get('disabled') and len(fields) < MAX_PARAMS:
            fields[key[:100]] = {
                'type': 'file' if entry.get('type') == 'file' else 'string',
                'description': _short(entry.get('description')),
            }
    content_type = _FORM_TYPE if mode != 'formdata' else _MULTIPART_TYPE
    return {'content_type': content_type, 'schema': {'type': 'object', 'properties': fields}}


def _postman_requests(entries, folder, depth, allowance):
    """(item, folder name) for every request, walking folders depth first."""
    for entry in _first(entries, PM_VISITS):
        if allowance.visits_left <= 0:
            # A folder repeated through aliases: stop here, the map gets marked truncated.
            allowance.truncated = True
            break
        allowance.visits_left -= 1
        children = entry.get('item') if isinstance(entry, dict) else None
        if isinstance(children, list):
            if depth < 30:
                inner = (_text_of(entry.get('name')) or folder)[:60]
                yield from _postman_requests(children, inner, depth + 1, allowance)
        elif isinstance(entry, dict) and 'request' in entry:
            yield entry, folder


def _postman_params(path, query_names, headers, skip) -> dict:
    found = {(name, 'path'): _param_row(name, 'path', True) for name in _TEMPLATE_VAR.findall(path)}
    for raw_name in query_names:
        name = _text_of(raw_name)
        if name and (name.lower(), 'query') not in skip:
            found[(name, 'query')] = _param_row(name, 'query', False)
    for header in _first(headers):
        live = isinstance(header, dict) and not header.get('disabled')
        key = header.get('key') if live else None
        if not isinstance(key, str):
            continue
        low = key.lower()
        if low != 'content-type' and (low, 'header') not in skip:
            about = _short(header.get('description'))
            found[(key, 'header')] = _param_row(key, 'header', False, about=about)
    return found


def _postman_ops(doc, base_url, skip, allowance):
    for item, folder in _postman_requests(doc.get('item'), '', 0, allowance):
        request = item['request']
        if isinstance(request, str):
            request = {'url': request, 'method': 'GET'}
        verb = (
            (_text_of(request.get('method')) or 'GET').upper() if isinstance(request, dict) else ''
        )
        if verb.lower() in _HTTP_METHODS:
            server, path, query_names = _pm_url(request.get('url'))
            params = _postman_params(path, query_names, request.get('header'), skip)
            yield {
                'method': verb,
                'path': normalize_path(server, path, base_url),
                'operation_id': '',
                'summary': _short(item.get('name')) or _short(request.get('description')),
                'tags': [folder] if folder else [],
                'params': list(params.values())[:MAX_PARAMS],
                'body': _postman_body(request.get('body'), allowance),
                'source': 'openapi',
                'verified': False,
            }


# --------------------------------------------------------------------------------------------
# Entry points
# --------------------------------------------------------------------------------------------
def _schemes_of(doc, kind):
    if kind != 'openapi3':
        return doc.get('securityDefinitions')
    components = doc.get('components')
    return components.get('securitySchemes') if isinstance(components, dict) else None


def _spent(allowance, row) -> bool:
    """Charge one row's serialized size; True once the description's byte allowance is gone."""
    allowance.bytes_left -= len(json.dumps(row))
    return allowance.bytes_left < 0


def parse_document(doc: dict, base_url: str) -> dict:
    """{"kind", "title", "operations", "truncated", "auth": {"style", "note"}}.

    SpecError for anything outside the three supported formats."""
    kind = _detect_kind(doc)
    if kind == '':
        raise SpecError('not an OpenAPI 3, Swagger 2 or Postman 2 document')
    info = doc.get('info') if isinstance(doc.get('info'), dict) else {}
    allowance = _ParseAllowance()
    if kind == 'postman':
        auth = _postman_auth(doc.get('auth'))
        rows = _postman_ops(doc, base_url, _auth_params(auth), allowance)
    else:
        auth = _auth_from_schemes(_RefIndex(doc), _schemes_of(doc, kind))
        rows = _openapi_ops(doc, base_url, kind, _auth_params(auth))
    kept, seen, cut = [], set(), False
    for row in rows:
        key = f'{row["method"]} {row["path"]}'
        if key in seen:
            continue
        if len(kept) >= MAX_OPERATIONS or _spent(allowance, row):
            cut = True
            break
        seen.add(key)
        kept.append(row)
    return {
        'kind': kind,
        'title': _short(info.get('title') or info.get('name') or '', 200),
        'operations': kept,
        'truncated': cut or allowance.truncated,
        'auth': auth,
    }


def _candidates(secrets, base):
    """(URLs to try in order, the docs link when it leads that list, else "")."""
    docs = str(secrets.get('docs_url') or '').strip()
    urls = []
    readable = False
    with contextlib.suppress(ValueError):
        split = urlsplit(docs)
        if split.scheme in ('http', 'https') and split.hostname:
            urls.append(docs)
        readable = True
    if not readable:
        docs = ''
    urls += [urljoin(base, probe.lstrip('/')) for probe in PROBE_PATHS]
    base_split = urlsplit(base)
    if base_split.path.strip('/'):
        urls += [f'{base_split.scheme}://{base_split.netloc}{probe}' for probe in PROBE_PATHS]
    leading = docs if urls and urls[0] == docs else ''
    return list(dict.fromkeys(urls)), leading


def _secret_in(text, secret_values) -> bool:
    """Whether `text` contains any secret, plain or URL-encoded."""
    haystack = str(text or '')
    forms = (
        form
        for secret in secret_values
        if secret and len(secret) >= 4
        for form in (secret, quote(secret, safe=''), quote_plus(secret))
    )
    return any(form in haystack for form in forms)


def _away_from_home(url, auth_query):
    """Drop the key's query parameters from a redirect that leaves the base origin.

    A server redirecting to `$request_uri` copies the entire query string, the key with it."""
    if auth_query:
        split = urlsplit(url)
        banned = {str(name) for name in auth_query}
        pairs = parse_qsl(split.query, keep_blank_values=True)
        url = urlunsplit(split._replace(query=urlencode([p for p in pairs if p[0] not in banned])))
    return url


async def _read_capped(resp):
    """The body as text, or (None, 'too_big') beyond MAX_SPEC_BYTES."""
    chunks, size = [], 0
    async for chunk in resp.aiter_bytes():
        size += len(chunk)
        if size > MAX_SPEC_BYTES:
            return None, 'too_big'
        chunks.append(chunk)
    data = b''.join(chunks)
    with contextlib.suppress(LookupError):  # an unknown charset ("utf8mb4") falls back to UTF-8
        return data.decode(resp.charset_encoding or 'utf-8', errors='replace'), ''
    return data.decode('utf-8', errors='replace'), ''


async def _follow(url, location, origin, trusted, auth_query, secret_values):
    """Where a redirect leads, or None when it may not be followed."""
    target = urljoin(url, location)
    if http_api_mcp._origin(target) != origin:
        target = _away_from_home(target, auth_query)
        if _secret_in(target, secret_values):
            return None
    if http_api_mcp._origin(target) in trusted or await oauth_mcp._public_https_url(target):
        return target
    return None


async def _download(client, url, origin, auth_headers, auth_query, extra, secret_values=()):
    """(text, reason) for one candidate URL; redirects are followed by hand.

    The key and the extra headers go only to the base origin, checked again on each hop. A hop
    that leaves both the base host and the address first asked for must carry no secret in its
    URL and must be a public https address; otherwise a description server could point the Naota
    server at loopback, the local network or a cloud metadata endpoint."""
    trusted = {origin, http_api_mcp._origin(url)}
    for _attempt in range(MAX_REDIRECTS + 1):
        at_home = http_api_mcp._origin(url) == origin
        headers = {
            'Accept': _ACCEPT,
            **(extra if at_home else {}),
            **(auth_headers if at_home else {}),
        }
        query = (auth_query or None) if at_home else None
        resp = await client.send(
            client.build_request('GET', url, headers=headers, params=query), stream=True
        )
        try:
            location = resp.headers.get('location') if resp.is_redirect else None
            if not location:
                if 200 <= resp.status_code < 300:
                    return await _read_capped(resp)
                return None, f'HTTP {resp.status_code}'
            url = await _follow(url, location, origin, trusted, auth_query, secret_values)
            if url is None:
                return None, 'redirect'
        finally:
            await resp.aclose()
    return None, 'redirects'


def _docs_problem(reason) -> str:
    if reason == 'too_big':
        return localefmt.chu(
            'File ở link tài liệu lớn hơn 10 MB.',
            'The file at the docs link is larger than 10 MB.',
        )
    if reason == 'web_page':
        return localefmt.chu(
            'Link tài liệu là một trang web, không phải file OpenAPI, Swagger hay Postman.',
            'The docs link is a web page, not an OpenAPI, Swagger or Postman file.',
        )
    return localefmt.chu(
        'Không tải được link tài liệu ({why}).',
        'Could not download the docs link ({why}).',
        why=reason,
    )


def _nothing_found_text() -> str:
    return localefmt.chu(
        'Không tìm thấy file mô tả API (OpenAPI, Swagger hoặc Postman) ở link tài liệu hay các '
        'đường dẫn quen thuộc. Có file đó thì dán link vào ô tài liệu của kết nối.',
        'No OpenAPI, Swagger or Postman description was found at the docs link or the usual '
        "paths. If you have one, paste its link into the connection's docs field.",
    )


async def _parsed(text):
    """The text as a supported description, or None."""
    try:
        loaded = await to_thread(load_text, text)
    except SpecError:
        return None
    return loaded if _detect_kind(loaded) else None


async def fetch_spec(secrets: dict) -> tuple:
    """(doc, source_url, error). Tries the docs link first, then the usual paths below the base
    URL, then the same paths at the root of the base URL's host."""
    creds = secrets or {}
    base, origin, problem = http_api_mcp._base(creds)
    if problem:
        return None, '', problem
    headers, query, hidden, auth_problem = http_api_mcp._auth(creds)
    if auth_problem:
        headers, query, hidden = {}, {}, []
    extra = http_api_mcp._extra_headers(creds)
    hidden = [*hidden, *extra.values()]
    urls, docs = _candidates(creds, base)
    deadline = monotonic() + FETCH_BUDGET_S
    docs_failure = ''
    async with httpx.AsyncClient(
        timeout=FETCH_TIMEOUT, follow_redirects=False, transport=http_api_mcp._transport
    ) as client:
        for url in urls:
            left = deadline - monotonic()
            if left <= 0:
                break
            is_docs = bool(docs) and url == docs
            fetching = _download(client, url, origin, headers, query, extra, hidden)
            try:
                # httpx times each read separately; a server sending one byte at a time never
                # trips that, so the download as a whole is held to the overall budget too.
                text, reason = await wait_for(fetching, left)
            except Exception as exc:  # noqa: BLE001 - a stranger's server; move to the next one
                text, reason = None, type(exc).__name__
            if text is None:
                docs_failure = reason if is_docs else docs_failure
                continue
            doc = await _parsed(text)
            if doc is not None:
                return doc, http_api_mcp._scrub(url, hidden), ''
            if is_docs:
                docs_failure = 'web_page'
    message = _nothing_found_text()
    if docs_failure:
        message = f'{_docs_problem(docs_failure)} {message}'
    return None, '', http_api_mcp._scrub(message, hidden)
