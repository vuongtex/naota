"""Credentials found by their field name are masked before text leaves the server.

    python tests/run.py secret_field_redaction

A shop's POS or shipping key has no known prefix (sk-, AIza...), so it is caught by the name of the
field that holds it: KEY=value lines (`cat .env`), JSON and Python-repr fields (a number included:
YAML loads an all-digit key as an int and json.dumps prints it bare), YAML lines. Code must stay
readable: env lookups, type hints, comparisons and counters keep their text.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import sys

from secret_redact import redact_secrets, secret_key_strength  # noqa: E402

_fails = []
SECRET = 206_917_355_481_720_664
HEX = 'b27c90fe4d1586a3' + 'e07b5d42c8f91a36'
MIXED = 'a8F3kd9sKd0alsQ2xx'


def check(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        _fails.append(name)


# ---- key policy ----
for key in (
    'api_key',
    'PANCAKE_API_KEY',
    'apiKey',
    'DB_PASSWORD',
    'client_secret',
    'shop_token',
    'access-token',
    'DB_PASS',
    'smtp_pw',
    'privateKey',
    'credentials',
):
    check(f'secret key: {key}', bool(secret_key_strength(key)))
for key in (
    'max_tokens',
    'token_total',
    'password_rules',
    'sort_key',
    'key',
    'port',
    'pass',
    'monkey',
    'keyboard',
):
    check(f'not a secret key: {key}', not secret_key_strength(key))

# ---- KEY=value ----
out = redact_secrets(f"PANCAKE_API_KEY={HEX}\nexport GHN_TOKEN='{MIXED}'\nDB_PASSWORD=hunter2\n")
check('env: opaque api key masked', HEX not in out and 'PANCAKE_API_KEY=' in out)
check('env: quoted token masked, quote kept', MIXED not in out and "GHN_TOKEN='" in out)
check('env: password masked at any length', 'hunter2' not in out)
for code in (
    'TOKEN=staging',
    'TOKEN_LIMIT=16000',
    "API_KEY = os.getenv('X')",
    'SECRET = os.urandom(16)',
    'if KEY == x:',
    'PASSWORD=$DB_PW',
    'PATH=/usr/bin',
    'DEBUG=true',
    'PASSWORD=***',
):
    check(f'env: kept as is: {code}', redact_secrets(code) == code)

# ---- structured data ----
# What a shop keeps for its shipping partner, its POS and a webhook, printed in the three ways it
# reaches a log: JSON, JSON stored as a string inside JSON, and a Python dict.
COURIER_KEY = 517_208_994_630_172_845  # some partners hand out keys made of digits only
POS_PIN = 40718
HOOK_TOKEN = 'n5Wq' + '8ZtK2' + 'pYc7RjL4'
COURIER = {'partner': 'ship-nhanh', 'api_key': COURIER_KEY, 'daily_limit': 1200}
POS = {'host': 'pos.shop.example', 'port': 8443, 'password': POS_PIN, 'max_tokens': 250000}
HOOK = {'url': 'https://shop.example/hook', 'verify_token': HOOK_TOKEN, 'retry_count': 3}
FLAGS = {'use_token': True, 'refresh_token': False, 'token_total': 1350000}


def as_json(record):
    return json.dumps(record, ensure_ascii=False, indent=2)


def as_json_in_json(record):
    return json.dumps({'event': 'saved', 'body': json.dumps(record)})


PRINTED = {'JSON': as_json, 'JSON in JSON': as_json_in_json, 'Python dict': repr}
for what, record, secret in (
    ('key made of digits', COURIER, COURIER_KEY),
    ('password that is a short number', POS, POS_PIN),
    ('token of mixed characters', HOOK, HOOK_TOKEN),
):
    for form, printed in PRINTED.items():
        out = redact_secrets(printed(record))
        check(f'{form}: {what} hidden', str(secret) not in out and '***' in out)

for form, printed in PRINTED.items():
    out = redact_secrets(printed(COURIER) + '\n' + printed(POS) + '\n' + printed(HOOK))
    plain = out.replace('\\', '').replace("'", '"')
    for kept in ('"daily_limit": 1200', '"port": 8443', '"max_tokens": 250000', '"retry_count": 3'):
        check(f'{form}: number kept: {kept}', kept in plain)
    flags = printed(FLAGS)
    check(f'{form}: true, false and counters untouched', redact_secrets(flags) == flags)

check(
    'JSON still parses, a masked number is a string now',
    json.loads(redact_secrets(as_json(COURIER))) == {**COURIER, 'api_key': '***'},
)
check(
    'JSON still parses, other numbers are still numbers',
    json.loads(redact_secrets(as_json(POS))) == {**POS, 'password': '***'},
)
outer = json.loads(redact_secrets(as_json_in_json(POS)))
check('JSON in JSON: the outer document parses', outer['event'] == 'saved')
inner = json.loads(outer['body'])
check('JSON in JSON: the inner text parses', inner == {**POS, 'password': '***'})

# ---- YAML lines ----
yaml = f'api_key: {SECRET}\npassword: str\nclient_secret: "abc"\napiKey: \'{MIXED}\',\nkey: value\n'
out = redact_secrets(yaml)
check('yaml: numeric key masked whole', str(SECRET) not in out and 'api_key: ***' in out)
check('yaml: quoted secret masked', 'client_secret: "***"' in out)
check('yaml: object literal key masked', MIXED not in out)
check('yaml: type hint kept', 'password: str\n' in out)
check('yaml: plain key line kept', 'key: value' in out)
for code in (
    "    password: str = ''",
    'def f(password: str, token: Optional[str]):',
    'The token is used to sign in. Use a strong password.',
    '{{api_key}}',
):
    check(f'code/prose kept: {code}', redact_secrets(code) == code)

# ---- the older prefix rules still run and are not double-masked ----
out = redact_secrets('OPENAI_API_KEY=sk-proj-abcdefghijklmnop1234')
check('prefix rule keeps its head...tail label', out == 'OPENAI_API_KEY=sk-pro...1234')

# ---- no pathological slowdown on big output ----
import time  # noqa: E402

big = ('{"api_key": "x", "token": 5} KEY=abc password: zz\n' * 20000) + '\\' * 50000 + 'A' * 100000
t0 = time.time()
redact_secrets(big)
check('1.2 MB of output masked in under 3 s', time.time() - t0 < 3)

if _fails:
    print(f'\n{len(_fails)} FAIL')
    sys.exit(1)
print('\nall ok')
