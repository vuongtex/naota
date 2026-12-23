"""Low-severity security fixes from the 2026-11-05 audit.

    python tests/python/test_va_bao_mat_thap_2026_11_05.py

No network.

 14. Public paths: "/health" is public only as that exact path, so /health/loop (stack traces,
     server paths) needs the login; the static mount keeps a prefix that ends WITH its slash.
 15. An API token with the "chat" scope reaches /chat and everything below it, never /chatbots.
 16. WhatsApp: a second customer file with the same name no longer overwrites the first one.
 17. naota_web_fetch and page watching connect to the exact address the private-network check
     approved (DNS rebinding), sending the real host in the Host header and as the TLS name.
"""

import asyncio, os, sys, tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-audit-low-')

from _paths import ROOT, SERVER  # noqa: E402,F401
from pathlib import Path  # noqa: E402

failures = []


def check(label, passed, detail=''):
    print(
        ('ok   ' if passed else 'FAIL ')
        + label
        + ('' if passed or not detail else '  ' + str(detail))
    )
    if not passed:
        failures.append(label)


def server_source(name):
    return Path(SERVER, name).read_text(encoding='utf-8')


# ---------------- 15. A chat-scope token ----------------
import account_wiring  # noqa: E402
import config  # noqa: E402

issued = account_wiring.parts().keys.create('t', scope='chat')
secret = issued.get('token') or issued.get('raw') or ''
check('15. a chat token was created', secret.startswith('nts_'), issued)

ALLOWED_FOR_CHAT = (
    '/chat',
    '/chat/stream',
    '/sessions',
    '/sessions/abc/messages',
    '/version',
    '/health',
)
DENIED_FOR_CHAT = (
    '/chatbots',
    '/chatbots/x/delete',
    '/chatbot-api/v1/turn',
    '/sessionsx',
    '/settings',
    '/healthz',
)
for path in ALLOWED_FOR_CHAT:
    check(f'15. chat token reaches {path}', account_wiring.parts().keys.check(secret, path) is not None)
for path in DENIED_FOR_CHAT:
    check(f'15. chat token does NOT reach {path}', account_wiring.parts().keys.check(secret, path) is None)

# ---------------- 14. /health is public as an exact path only ----------------
import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

check('14. /health is an exact public path', '/health' in main._AUTH_PUBLIC_EXACT)
check(
    '14. no public prefix without its trailing slash',
    all(prefix.endswith('/') for prefix in main._AUTH_PUBLIC_PREFIX),
    main._AUTH_PUBLIC_PREFIX,
)
main.cfgmod.gate_active = lambda: True
main.cfgmod.auth_enabled = lambda: True
anonymous = TestClient(main.app, base_url='http://localhost:7777')
check('14. /health still answers without login', anonymous.get('/health').status_code == 200)
check('14. /health/loop needs the login', anonymous.get('/health/loop').status_code == 401)
check(
    "14. the dashboard's static files still load without login",
    anonymous.get('/static/i18n/vi.json').status_code == 200,
)

# ---------------- 16. WhatsApp file names ----------------
save_block = (
    server_source('whatsapp_bot.py')
    .split('def _store_download(', 1)[-1]
    .split('target.write_bytes(data)', 1)[0]
)
check(
    '16. WhatsApp picks a free name before writing (no overwrite)',
    'while target.exists():' in save_block and ".lstrip('.')" in save_block,
)

# ---------------- 17. Fetches are pinned to the vetted address ----------------
import httpx, socket, web_address, web_tools  # noqa: E402

PUBLIC_IP = '93.184.216.34'
METADATA_IP = '169.254.169.254'
dns_answers = []


def rebinding_getaddrinfo(host, port, *args, **kwargs):
    # Once the queued answers run out, the name points inside: that is the rebinding attack.
    ip = dns_answers.pop(0) if dns_answers else METADATA_IP
    family = socket.AF_INET6 if ':' in ip else socket.AF_INET
    return [(family, socket.SOCK_STREAM, 6, '', (ip, port))]


web_address.socket.getaddrinfo = rebinding_getaddrinfo
connections = []


def record_and_answer(request):
    connections.append(
        (request.url.host, request.headers.get('host'), request.extensions.get('sni_hostname'))
    )
    return httpx.Response(
        200,
        text='<html><title>T</title><p>xin chao</p></html>',
        headers={'content-type': 'text/html'},
    )


web_tools._TRANSPORT = httpx.MockTransport(record_and_answer)
dns_answers[:] = [PUBLIC_IP]
final_url, title, text = asyncio.run(web_tools._tai('https://rebind.example/a'))
check(
    '17. web_fetch connects to the vetted public address, not a second lookup',
    connections and connections[-1][0] == PUBLIC_IP,
    connections,
)
check(
    '17. the Host header keeps the real host',
    connections and connections[-1][1] == 'rebind.example',
    connections,
)
check(
    '17. TLS name (SNI and certificate check) is the real host',
    connections and connections[-1][2] == 'rebind.example',
    connections,
)
check(
    '17. the page reads normally',
    'xin chao' in text and final_url == 'https://rebind.example/a',
    (final_url, text),
)

dns_answers[:] = [METADATA_IP]
try:
    asyncio.run(web_tools._tai('https://rebind.example/b'))
    check('17. a name that resolves inside is still refused', False)
except web_tools.LoiWeb:
    check('17. a name that resolves inside is still refused', True)

def reaching(address, ip):
    """What the client is told for an approved address."""
    asked = web_address.Route(httpx.URL(address), [ip]).request()
    return str(asked['url']), asked['headers'], asked['extensions']


check(
    '17. an address that is an IP already keeps its form',
    reaching('http://1.2.3.4/', '1.2.3.4') == ('http://1.2.3.4/', {'Host': '1.2.3.4'}, {}),
)
v6_url, v6_headers, _ = reaching('http://v6.example/x', '2606:2800::1')
check(
    '17. IPv6 is bracketed and the Host header keeps the name',
    v6_url == 'http://[2606:2800::1]/x' and v6_headers == {'Host': 'v6.example'},
    (v6_url, v6_headers),
)

print()
if failures:
    print(f'FAIL {len(failures)} test: ' + ', '.join(failures))
    sys.exit(1)
print('TẤT CẢ PASS')
