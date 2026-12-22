"""What the credential filter hides, what it leaves alone, and how long it may take.

    python tests/run.py secret_leaks

Each row is a text as it really turns up in a chat, a log or a terminal, with the exact text that
may leave the server. Every row is also masked twice (nothing may change the second time) and, when
it is JSON, parsed afterwards. The Vietnamese rows run once more with decomposed accents, which is
how macOS and iPhones write them. The last part repeats hostile fragments up to 1 MB: an output
that needs minutes to mask blocks the whole server.

All keys are made up and put together from pieces, so that no scanner takes this file for a leak.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import random
import string
import sys
import time
import unicodedata

from secret_redact import redact_secrets, secret_key_strength  # noqa: E402

_fails = []

K24 = 'Vq7tR2xL' + 'm9Kc4WnZ' + '8hYd3BsF'
K24_SHOWN = 'Vq7tR2...3BsF'
H32 = '4be1c07d' + '93fa6528' + 'd1c6b04e' + '7a9f23c5'
H32_SHOWN = '4be1c0...23c5'
K16 = 'Rt5nW8qz' + 'Lx3Pv7Ke'
D18 = '864209' + '753186' + '420975'
U16 = 'QRSTUVWX' + 'YZ234567'
BASIC = 'c2hvcDpI' + 'b2FAMjAyNg=='
JWT = 'eyJ' + 'hbGciOiJIUzI1NiJ9' + '.' + 'eyJ' + 'zdWIiOiJsYW4ifQ' + '.' + K24


def check(name, cond):
    if not cond:
        print('FAIL ' + name)
        _fails.append(name)


def parses(text):
    try:
        json.loads(text)
    except ValueError:
        return False
    return True


def masked(text, want):
    out = redact_secrets(text)
    check(f'{text!r}\n     -> {out!r}\n   want {want!r}', out == want)
    check(f'second pass changes {out!r}', redact_secrets(out) == out)
    if parses(text):
        check(f'no longer JSON: {out!r}', parses(out))


def table(title, rows):
    """Rows are `(text, wanted text)`, or a text alone that has to stay as it is."""
    before = len(_fails)
    for row in rows:
        text, want = row if isinstance(row, tuple) else (row, row)
        masked(text, want)
    print(f'{"ok  " if len(_fails) == before else "FAIL"} {title}: {len(rows)} rows')


def vietnamese(title, rows):
    """The same rows, also with decomposed accents. The mask is ASCII, so NFD of it is itself."""
    pairs = [row if isinstance(row, tuple) else (row, row) for row in rows]
    table(title, pairs)
    table(title + ', NFD', [tuple(unicodedata.normalize('NFD', t) for t in p) for p in pairs])


# ---- the public functions ----
for value in ('', None, 5, b'password=hunter2', ['x']):
    check(f'returned as is: {value!r}', redact_secrets(value) is value)
for odd in ('\ud800password=\udfff', '\x00\x01token: \x00', '\u2028password:\u2029x', '\x85=\x1c'):
    check(f'no exception on {odd!r}', isinstance(redact_secrets(odd), str))
for key in (
    'X-Api-Key shop.api-key aws_secret_access_key SecretAccessKey refreshToken PGPASSWORD '
    'MYSQL_PWD webhook_secret mat_khau matKhau MAT_KHAU_MOI khoa_api'
).split():
    check(f'credential name: {key}', secret_key_strength(key))
for key in [None, ''] + (
    'public_key cache_key primary_key foreign_key private_key_id tokens total_tokens token_type '
    'expires_in passwordless password_reset compass bypass nextPageToken'
).split():
    check(f'ordinary name: {key}', secret_key_strength(key) == '')
print('ok   public functions' if not _fails else 'FAIL public functions')

# ---- mask format ----
table(
    'mask format',
    [
        (f'access_token={K24}', f'access_token={K24_SHOWN}'),
        (f'access_token={K16}', 'access_token=***'),
        (f'"api_key": {D18}', '"api_key": "***"'),
        (f"{{'api_key': {D18}}}", "{'api_key': '***'}"),
        (f'{{\\"api_key\\": {D18}}}', '{\\"api_key\\": \\"***\\"}'),
        (f'api_key: {D18}', 'api_key: ***'),
        ('password=hunter2***x9', 'password=***'),
        ('a=1\r\nDB_PASSWORD=hunter2\r\nb=2\r\n', 'a=1\r\nDB_PASSWORD=***\r\nb=2\r\n'),
        ('loi ' + 'sk-' + 'abcdefghijklmnopqrstuvwxyz12', 'loi sk-abc...yz12'),
        ('password=' + 'sk-' + K24, 'password=***'),
        f'token={K24_SHOWN}',
        f'Authorization: Bearer {K24_SHOWN}',
        f'?access_token={K24_SHOWN}&a=1',
        f'{{"api_key": "{K24_SHOWN}"}}',
    ],
)

# ---- keys with a known look ----
table(
    'vendor keys',
    [
        ('ghs_' + K24, 'ghs_Vq...3BsF'),
        ('github_pat_' + '11AB_' + K24, 'github...3BsF'),
        ('xoxb-' + '1234567890-' + K24, 'xoxb-1...3BsF'),
        ('id=' + 'AKIA' + U16, 'id=AKIAQR...4567'),
        ('sk_live_' + K24, 'sk_liv...3BsF'),
        ('whsec_' + K24, 'whsec_...3BsF'),
        ('glpat-' + K24, 'glpat-...3BsF'),
        ('see ' + 'glpat-' + K24 + '.', 'see glpat-...3BsF.'),
        ('npm_' + K24 + 'a1b2c3d4e5f6', 'npm_Vq...e5f6'),
        ('GOCSPX-' + K24, 'GOCSPX...3BsF'),
        ('ya29.' + 'a0' + K24, 'ya29.a...3BsF'),
        ('EAAG' + K24, 'EAAGVq...3BsF'),
        ('AIza' + 'Sy' + K24 + 'q1w2e3r4t', 'AIzaSy...3r4t'),
        ('ASIA' + U16, 'ASIAQR...4567'),
        ('gsk_' + K24, 'gsk_Vq...3BsF'),
        ('hf_' + K24, 'hf_Vq7...3BsF'),
        ('nvapi-' + K24, 'nvapi-...3BsF'),
        ('rk_live_' + K24, 'rk_liv...3BsF'),
        ('tvly-' + K24, 'tvly-V...3BsF'),
        ('xai-' + K24, 'xai-Vq...3BsF'),
        ('xapp-' + '1-' + K24, 'xapp-1...3BsF'),
        ('"' + 'ghp_' + 'Ab3dEf7hIj' + '"', '"***"'),
        (f'jwt {JWT} end', 'jwt eyJhbG...3BsF end'),
        ('eyJ' + 'hbGciOiJIUzI1NiJ9', 'eyJhbG...NiJ9'),
        (
            '{"log": "start\\n' + 'sk-proj-' + K24 + '\\nend"}',
            '{"log": "start\\nsk-pro...3BsF\\nend"}',
        ),
        ('{"log": "x\\npassword=hunter2\\nretry"}', '{"log": "x\\npassword=***\\nretry"}'),
        (
            'https://api.telegram.org/file/bot' + '123456789:' + 'AA' + H32 + '/photos/x.jpg',
            'https://api.telegram.org/file/bot123456789:***/photos/x.jpg',
        ),
        (f'got Bearer {K24} back', f'got Bearer {K24_SHOWN} back'),
        (f'Basic {BASIC}', 'Basic ***'),
        ('eyJ' + '0eXAiOiJKV1Qi', '***'),  # cut inside the header
        ('shpat_' + H32, 'shpat_...23c5'),
        (
            'https://hooks.slack.com/services/T01AB/B04EF/' + K24,
            'https://hooks.slack.com/services/***',
        ),
        (
            'https://discord.com/api/webhooks/112233445566/' + K24 + K24,
            'https://discord.com/api/webhooks/112233445566/***',
        ),
        (f'C:\\new\\token={K24}', f'C:\\new\\token={K24_SHOWN}'),
    ],
)
IMAGE = 'iVBORw0KGgoAAAANSUhEUgAA/' + 'EAAG' + K24 + '/' + H32 + '+' + H32 + 'AAAASUVORK5CYII='
table(
    'words that only begin like a key',
    [
        'sk-learn',
        '.sk-fading-circle',
        'x' + 'sk-abcdefghij1234567890',
        'ta' + 'sk-1234567890123',
        'npm_config_registry npm_lifecycle_event hf_hub_download',
        'pk_live_' + K24,
        'EAA is short',
        'AKIA',
        'commit ' + H32 + '4be1c07d',
        '3f2b8c1a-90de-4c57-8a11-7be0d2c4f6a9',
        f'sha256:{H32}{H32}',
        f'<img src="data:image/png;base64,{IMAGE}">',
        'order 20261222001',
        'eyJ' + '1c2VyIjoxfQ',  # JSON, but not the header of a token
        f'an unlabelled {K24} stays',
        'Bearer authentication, the bearer of news, Basic authentication',
    ],
)

# ---- private keys ----
RSA = 'RSA PRIVATE KEY'
B = '-----BEGIN ' + RSA + '-----'
E = '-----END ' + RSA + '-----'
M1 = ('MIIEvQIBADANBgkq' + 'hkiG9w0BAQEFAASC') * 2
M2 = ('BKcwggSjAgEAAoIB' + 'AQC7VJTUt9Us8cKj') * 2
HEADERS = 'Proc-Type: 4,ENCRYPTED\nDEK-Info: AES-128-CBC,0011AABB\n\n'
CHANCE = 'EAAG' + K24 + H32 + 'wxyz'  # begins like a Facebook token
CERT = f'-----BEGIN CERTIFICATE-----\n{M1}\n{CHANCE}\n-----END CERTIFICATE-----'
rows = [
    (f'{B}\n{M1}\n{M2}\n{E}', f'{B}\n***\n{E}'),
    (f'{B}\r\n{M1}\r\n{M2}\r\n{E}\r\n', f'{B}\r\n***\r\n{E}\r\n'),
    (f'key: |\n  {B}\n  {M1}\n  {E}\nport: 1', f'key: |\n  {B}\n  ***\n  {E}\nport: 1'),
    (f'{B}\n{HEADERS}{M1}\n{M2}\n{E}', f'{B}\n***\n{E}'),
    (
        f'{{"private_key": "{B}\\n{M1}\\n{M2}\\n{E}\\n", "type": "x"}}',
        f'{{"private_key": "{B}\\n***\\n{E}\\n", "type": "x"}}',
    ),
    (f'{B} {M1} {M2} {E}', f'{B} *** {E}'),
    (f'{B}\n{M1}\n{M2[:32]}', f'{B}\n***'),
    (f'{B}\n{M1}\n{M2}\n[exit code 1]', f'{B}\n***\n[exit code 1]'),
    (f'{B}\n{M1}\n{M2}\ndone in 3 s', f'{B}\n***\ndone in 3 s'),
    (f'{{"private_key": "{B}\\n{M1}', f'{{"private_key": "{B}\\n***'),
    (f'{M1}\n{M2}\n{E}\ndone', f'***\n{E}\ndone'),
    (f'{M1[20:]}\n{M2}\nQw==\n{E}\ndone', f'***\n{E}\ndone'),
    (f'"{B}",\n"{M1}",\n"{M2}",\n"{E}"', f'"{B}",\n"***",\n"***",\n"{E}"'),
    (f'{B}\n{M1}\n{E}\nand\n{B}\n{M2}\n{E}', f'{B}\n***\n{E}\nand\n{B}\n***\n{E}'),
    (f'{CERT}\n{B}\n{M1}\n{E}\n', f'{CERT}\n{B}\n***\n{E}\n'),
    CERT,
    CERT.replace('CERTIFICATE', 'PUBLIC KEY'),
    CERT.replace('CERTIFICATE', 'PGP PUBLIC KEY BLOCK'),
    f'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI{K24}{K16} lan@shop',
    f'if "{B}" in text:',
    f'The file starts with {B}.',
    B,
    f'{B}\n',
]
for title in ('PRIVATE KEY', 'EC PRIVATE KEY', 'DSA PRIVATE KEY', 'ENCRYPTED PRIVATE KEY'):
    rows.append((f'{B}\n{M1}\n{E}'.replace(RSA, title), f'{B}\n***\n{E}'.replace(RSA, title)))
for title in ('OPENSSH PRIVATE KEY', 'PGP PRIVATE KEY BLOCK'):
    rows.append((f'{B}\n{M1}\n{E}'.replace(RSA, title), f'{B}\n***\n{E}'.replace(RSA, title)))
SSH2 = 'SSH2 ENCRYPTED ' + 'PRIVATE KEY ----'
ssh2 = '---- BEGIN ' + SSH2 + '\n{}\n---- END ' + SSH2
rows.append((ssh2.format('Comment: "shop"\n' + M1), ssh2.format('***')))
table('private keys', rows)
once = json.dumps({'private_key': f'{B}\n{M1}\n{M2}\n{E}\n', 'type': 'x'})
twice = redact_secrets(json.dumps({'body': once}))
check(
    'private key in JSON inside JSON',
    json.loads(json.loads(twice)['body']) == {'private_key': f'{B}\n***\n{E}\n', 'type': 'x'},
)

# ---- fields ----
table(
    'fields',
    [
        (f'PANCAKE_API_KEY={H32}', f'PANCAKE_API_KEY={H32_SHOWN}'),
        (f"export GHN_TOKEN='{K24}'", f"export GHN_TOKEN='{K24_SHOWN}'"),
        ('DB_PASSWORD={x9$kd!2q', 'DB_PASSWORD=***'),
        ('DB_PASSWORD=ab,c9;ef&"gh', 'DB_PASSWORD=***'),
        ('os.environ["DB_PASSWORD"] = "hunter2"', 'os.environ["DB_PASSWORD"] = "***"'),
        ('PGPASSWORD=hunter2 psql -h db', 'PGPASSWORD=*** psql -h db'),
        (f'aws_secret_access_key = wJq7/Tn2{K24}', 'aws_secret_access_key = wJq7/T...3BsF'),
        ('$env:DB_PASSWORD="hunter2"', '$env:DB_PASSWORD="***"'),
        ('{"password": "hunter2", "port": 8080}', '{"password": "***", "port": 8080}'),
        ('{"password"\n : \n"hunter2"}', '{"password"\n : \n"***"}'),
        ('{\\"password\\": \\"hunter2\\"}', '{\\"password\\": \\"***\\"}'),
        (r'\\\"password\\\": \\\"hunter2\\\"', r'\\\"password\\\": \\\"***\\\"'),
        ('{\'password\': \'it"s mine\'}', "{'password': '***'}"),
        ('password="can\'t guess this one"', 'password="***"'),
        ('password="correct horse battery staple"', 'password="***"'),
        ('password="ab\\"cd99" next', 'password="***" next'),
        ('DB_PASSWORD="ab\\"cd9 ef\\\\gh"', 'DB_PASSWORD="***"'),
        ('{"password": "a\\"b\\"c9"}', '{"password": "***"}'),
        ('{"password": "ends with\\\\", "a": 1}', '{"password": "***", "a": 1}'),
        ('{\\"password\\": \\"a\\\\\\"b9\\"}', '{\\"password\\": \\"***\\"}'),
        ('db_password: \'say "hi" 42x\' end', "db_password: '***' end"),
        ('SECRET_KEY=django-insecure-(ab1)$def', 'SECRET_KEY=django...$def'),
        ("SECRET_KEY='$ecretPassw0rd!'", "SECRET_KEY='***'"),
        (
            'Data Source=kho01;User Id=banhang;Password=Hoa@2026;Timeout=5',
            'Data Source=kho01;User Id=banhang;Password=***;Timeout=5',
        ),
        (
            'login failed user=shop01 password=hunter2xyz retry',
            'login failed user=shop01 password=*** retry',
        ),
        ("'password' => 'hunter2',", "'password' => '***',"),
        ('password: hunter2  # tạm', 'password: ***  # tạm'),
        ('- password: hunter2', '- password: ***'),
        (f'X-Api-Key: {K24}', f'X-Api-Key: {K24_SHOWN}'),
        ('{"password": 123456}', '{"password": "***"}'),
        ('MYSQL_PWD=/x9y8z7', 'MYSQL_PWD=***'),
        ('{"log": "password=\'hunter2"}', '{"log": "password=\'***"}'),
        (f'a?x=1&amp;access_token={K24}', f'a?x=1&amp;access_token={K24_SHOWN}'),
        (f'page_token={K24}', f'page_token={K24_SHOWN}'),
        ('token: 123456', 'token: ***'),
        ('DB_PASSWORD=pass', 'DB_PASSWORD=***'),
        ('DB_PASSWORD=ok', 'DB_PASSWORD=***'),
        ('- "POSTGRES_PASSWORD=Tr0ng&Nghia=1"', '- "POSTGRES_PASSWORD=***"'),
        ('docker run -e DB_PASSWORD=Tr0ng&Nghia=1 img', 'docker run -e DB_PASSWORD=*** img'),
        ("define('DB_PASSWORD', 'hunter2');", "define('DB_PASSWORD', '***');"),
        ('ENV DB_PASSWORD hunter2', 'ENV DB_PASSWORD ***'),
        ('setx DB_PASSWORD hunter2', 'setx DB_PASSWORD ***'),
        ('{"name":"DB_PASSWORD","value":"hunter2"}', '{"name":"DB_PASSWORD","value":"***"}'),
        ('{"name": "DB_PASSWORD", "value": 482913}', '{"name": "DB_PASSWORD", "value": "***"}'),
        ('- name: DB_PASSWORD\n  value: hunter2\n', '- name: DB_PASSWORD\n  value: ***\n'),
        (f'<add key="ApiKey" value="{K24}" />', f'<add key="ApiKey" value="{K24_SHOWN}" />'),
        ('<password>hunter2</password>', '<password>***</password>'),
        (f'//registry.npmjs.org/:_auth={BASIC}', '//registry.npmjs.org/:_auth=***'),
        ('**Password:** hunter2', '**Password:** ***'),
        ('**Password**: hunter2', '**Password**: ***'),
        ('- **Password**: `hunter2`', '- **Password**: `***`'),
        ('| Password | hunter2 |', '| Password | *** |'),
        ('Your temporary password is: hunter2', 'Your temporary password is: ***'),
        ('PW: hunter2', 'PW: ***'),
        ('machine h.vn login lan password matkhau', 'machine h.vn login lan password ***'),
        ('password: str = "hunter2"', 'password: str = "***"'),
    ],
)
table(
    'a plain word as a password',
    [
        ('password=matkhau', 'password=***'),
        ('DB_PASSWORD=matkhau', 'DB_PASSWORD=***'),
        ('DB_PASSWORD = matkhau', 'DB_PASSWORD = ***'),
        ('export db_password=matkhau', 'export db_password=***'),
        ('user=shop password=matkhau host=db', 'user=shop password=*** host=db'),
        ('user=shop;password=matkhau;', 'user=shop;password=***;'),
        ('?user=a&password=matkhau', '?user=a&password=***'),
        ('password="matkhau"', 'password="***"'),
        ('port: 1\npassword: anhyeuem\nhost: db', 'port: 1\npassword: ***\nhost: db'),
        'connect(password=password)',
        'connect(host=h, password=pw)',
        'password = os.getenv("X")',
        'password=self.password',
        'password=db_password',
        'connect(\n    password=settings_pw,\n)',
        'password = user_input',
        'password = request.form["password"]',
        'password = matkhau',
        'password: str',
        'password: string',
        'password: None',
        'password: required',
        'password: use a strong one and keep it safe',
    ],
)
table(
    'fields that hold no secret',
    [
        'password=""',
        'password=',
        'password: false',
        'credentials: "none"',
        'password: SecretStr',
        'password: Optional[str]',
        '{"password": "Password"}',
        '{"password": "Mật khẩu"}',
        'password="${DB_PW}"',
        'password=%DB_PW%',
        'password=%(pw)s',
        'password={pw}',
        'api_key={{ api_key }}',
        'password=<password>',
        'password=os.environ["PW"]',
        'password: process.env.DB_PW,',
        'VALUES (password=:password)',
        'password=?',
        'password=getpass()',
        'token=data["token"]',
        'password=****',
        'password=xxxx',
        'token: ••••4c1e',
        'password=[REDACTED]',
        'PWD=/home/shop/app',
        "fetch(url, {credentials: 'include'})",
        "credentials: 'same-origin'",
        'if (password === other) {}',
        'password != other',
        '{"password": {"min": 8}}',
        '{"credentials": ["a", "b"]}',
        '{"input_token": 1200, "output_token": 1350000}',
        'max_tokens=8192 token_total=15 tokens=420',
        'TOKEN_LIMIT=16000',
        '"total_token": 250000',
        'price_per_token: 0.000015',
        '{"token": true}',
        '"token": 42',
        'api_key: 12345',
        f'{{"nextPageToken": "{K24}", "next_page_token": "{H32}"}}',
        f'prevPageToken={K24} nextSyncToken={K24}',
    ],
)
table(
    'code and prose',
    [
        'TOKEN=staging',
        "API_KEY = os.getenv('X')",
        'SECRET = os.urandom(16)',
        'if KEY == x:',
        'PASSWORD=$DB_PW',
        'PATH=/usr/bin',
        'DEBUG=true',
        'PASSWORD=***',
        'api_key = "abc"',
        'api_key="YOUR_API_KEY"',
        'if password == other:',
        "    password: str = ''",
        'password: string;',
        'def f(password: str, token: Optional[str]):',
        'The token is used to sign in. Use a strong password.',
        '{{api_key}}',
        'password_reset=abc123x passwordless=true',
        'password=None token=null',
        'secret: tôi thích màu xanh',
        'time 12:30 token: ok',
        'token = await getToken()',
        'const token = tokens[0]',
        'token: user_token',
        "{'sort_key': 'name'}",
        'key: value',
        'password = input("Password: ")',
        'WHERE password=%s',
        'if "password" in data:',
        "_VERDICT_PASS = 'pass'",
        'parser.add_argument("--password", type=str, default=None)',
        'parser.add_argument("--password", required=True)',
        'parser.add_argument("--password",\n    type=str)',
        '["--password", "--verbose"]',
        'The password is required. The password is encrypted.',
        'login form password field',
        'token = page_hub.new_token(shop)',
        '{"name": "password", "type": "text", "value": ""}',
        'print("password=", pw, "token: ", tok)',
        'url = "a?password=" + pw + "&x=" + x',
        "{'secret_key': 'app_secret', 'client_secret': 'GOOGLE_CLIENT_SECRET'}",
        "label = has_password ? 'form.new_pw' : 'form.first_step'",
        'env = dict(\n    PWD=self.folder,\n)',
        "{type: 'text', secret: 1},",
        'PAGES_PER_PASS = 5  # pages read in one pass',
        'a real token starts with ' + 'sk-ant-oat01-.',
        "('invalid authorization', 'oauth error', 'failed to')",
        'ADMIN_PASSWORD=your-strong-password',
        'http://user:mat-khau@host:port',
        'send it as Authorization: Bearer ntc_... or Authorization: Bearer (the usual way)',
        '{"common.password": "Mật khẩu", "login.pass": "Được"}',
    ],
)
opaque = [
    H32,
    H32[:16],
    K16,
    K24,
    'Ab12Cd34' + 'Ef56Gh78',
    'k3v9x2' + 'b7n4q8',
    'b27c90fe4d' + '1586a3e07b',
    'q7Rk/2Xb' + '+Vn9Lw4c' + 'Tz==',
    '3f2b8c1a-90de-4c57-8a11-7be0d2c4f6a9',
    'qzxvkwjh' + 'plmtrgbn' + 'dsfcyaeu' + 'ioqwzxkj',
    '482913',
]
for value in opaque:
    for text in (f'token={value}', f'token: "{value}"', f'?access_token={value}'):
        check(f'opaque: {text}', value not in redact_secrets(text))
table(
    'values that are not opaque',
    [
        f'token={value}'
        for value in (
            'local CPU abc ok 5000 12:30 v1.2.3 user_token get_page_token self.token '
            'token_limit_exceeded nguyen-van-a-dai-qua-la-dai shopConfigLoaderFactory 2026-12-22 '
            '2026-12-22T10:00:00Z application/json server/app.py YOUR_API_KEY my-secret-name '
            'https://shop.vn/lay-token'
        ).split()
    ],
)

# ---- random keys under a credential name ----
# Hundreds of keys per alphabet and length; the share that is not hidden has to stay below a limit.
LETTERS = string.ascii_letters
ALPHABETS = {
    'base32': string.ascii_uppercase + '234567',
    'both letter cases': LETTERS,
    'lower case and digits': string.ascii_lowercase + string.digits,
    'upper case and digits': string.ascii_uppercase + string.digits,
    'base62': LETTERS + string.digits,
    'base64url': LETTERS + string.digits + '-_',
    'hex': string.hexdigits[:16],
}
KEYED = ['api_key={}', 'SHOP_TOKEN={}', 'X-Api-Key: {}', 'https://x.vn/a?key={}']
KEYED += ['{{"token": "{}"}}']
dice = random.Random(20261223)


def random_key(alphabet, length):
    return ''.join(dice.choice(alphabet) for _ in range(length))


def leaked(make, count=600):
    keys = [make() for _ in range(count)]
    texts = [KEYED[i % len(KEYED)].format(key) for i, key in enumerate(keys)]
    return sum(key in redact_secrets(text) for key, text in zip(keys, texts)) / count


before = len(_fails)
for name, alphabet in ALPHABETS.items():
    for length, most in ((16, 0.05), (20, 0.02), (24, 0.015), (32, 0.01), (40, 0.01)):
        share = leaked(lambda: random_key(alphabet, length))
        check(f'{name}, {length} characters: {share:.1%} not hidden', share <= most)
groups = string.ascii_uppercase + string.digits
for size in (4, 5):
    share = leaked(lambda: '-'.join(random_key(groups, size) for _ in range(5)))
    check(f'licence key in groups of {size}: {share:.1%} not hidden', share == 0)
print('ok   random keys' if len(_fails) == before else 'FAIL random keys')

# ---- headers and cookies ----
table(
    'authorization',
    [
        (f'Authorization: Bearer {K24}', f'Authorization: Bearer {K24_SHOWN}'),
        (f'AUTHORIZATION: bearer {K24}', f'AUTHORIZATION: bearer {K24_SHOWN}'),
        ('authorization: Token abc1234', 'authorization: Token ***'),
        (f'Proxy-Authorization: Basic {BASIC}', 'Proxy-Authorization: Basic ***'),
        (f'Authorization: {K24}', f'Authorization: {K24_SHOWN}'),
        (f'Authorization={K24}', f'Authorization={K24_SHOWN}'),
        (
            f'{{"Authorization": "Bearer {K24}", "Accept": "*/*"}}',
            f'{{"Authorization": "Bearer {K24_SHOWN}", "Accept": "*/*"}}',
        ),
        (f"{{'Authorization': 'Bearer {K24}'}}", f"{{'Authorization': 'Bearer {K24_SHOWN}'}}"),
        (
            f'{{\\"Authorization\\": \\"Bearer {K24}\\"}}',
            f'{{\\"Authorization\\": \\"Bearer {K24_SHOWN}\\"}}',
        ),
        ('{"Authorization": 387461071}', '{"Authorization": "***"}'),
        (f'{{"authorization": "{K24}"}}', f'{{"authorization": "{K24_SHOWN}"}}'),
        (
            f'curl -H "Authorization: Bearer {K24}" https://x.vn',
            f'curl -H "Authorization: Bearer {K24_SHOWN}" https://x.vn',
        ),
        (
            f"curl -H 'Authorization: Bearer {K24}' https://x.vn",
            f"curl -H 'Authorization: Bearer {K24_SHOWN}' https://x.vn",
        ),
        (
            f'Authorization: Digest username="lan", response="{H32}"',
            'Authorization: Digest ***',
        ),
        (
            f'Authorization: AWS4-HMAC-SHA256 Credential=AK/2026, Signature={H32}\nHost: x',
            'Authorization: AWS4-HMAC-SHA256 ***\nHost: x',
        ),
        (
            f'{{"log": "Authorization: Digest username=\\"lan\\", response=\\"{H32}\\""}}',
            '{"log": "Authorization: Digest ***"}',
        ),
        (f'Authorization: Bearer\n {K24}', f'Authorization: Bearer\n {K24_SHOWN}'),
        (
            f"send: b'GET / HTTP/1.1\\r\\nAuthorization: Bearer {K24}\\r\\n'",
            f"send: b'GET / HTTP/1.1\\r\\nAuthorization: Bearer {K24_SHOWN}\\r\\n'",
        ),
        (f"(b'Authorization', b'Bearer {K24}')", f"(b'Authorization', b'Bearer {K24_SHOWN}')"),
        ('Authorization: Bearer x)y9Zq(k', 'Authorization: Bearer ***'),
        'Authorization: Bearer {token}',
        'Authorization: Bearer <token>',
        'Authorization: Bearer $TOKEN',
        'Authorization: Bearer ***',
        'authorization: required',
        'Authorization: Bearer',
        'The Authorization header is missing.',
        'headers["Authorization"] = f"Bearer {token}"',
        'authorization = request.headers.get("Authorization")',
    ],
)
table(
    'cookies',
    [
        (f'Cookie: session={K24}; theme=dark', 'Cookie: session=***; theme=***'),
        (f'Set-Cookie: sid={K24}; Path=/; HttpOnly', 'Set-Cookie: sid=***; Path=/; HttpOnly'),
        (
            'set-cookie: sid=ab1; Expires=Wed, 21 Oct 2026 07:28:00 GMT; Max-Age=60; Secure',
            'set-cookie: sid=***; Expires=Wed, 21 Oct 2026 07:28:00 GMT; Max-Age=60; Secure',
        ),
        (f'{{"cookie": "sid={K24}; a=1"}}', '{"cookie": "sid=***; a=***"}'),
        (
            f"curl -H 'Cookie: sid={K24}' https://x.vn",
            "curl -H 'Cookie: sid=***' https://x.vn",
        ),
        (f'curl --cookie "sid={K24}" https://x.vn', 'curl --cookie "sid=***" https://x.vn'),
        (f'curl -b sid={K24} https://x.vn', 'curl -b sid=*** https://x.vn'),
        'Cookie: chấp nhận tất cả',
        'The cookie is missing.',
        'cookies = load()',
        'Cookie:',
        'curl -b jar.txt https://x.vn',
    ],
)

# ---- links ----
table(
    'links',
    [
        ('redis://:cachePw2026x@h:6379/0', 'redis://:***@h:6379/0'),
        ('postgres://u:p@ss9@db/x', 'postgres://u:***@db/x'),
        ('mysql://u:Pa:ss/w0rd@db/x', 'mysql://u:***@db/x'),
        ('https://u:p4ss/word@host/x', 'https://u:***@host/x'),
        ('postgres://u:p@ss/w0rd@db/x', 'postgres://u:***@db/x'),
        ('postgresql+psycopg2://u:password@db/x', 'postgresql+psycopg2://u:***@db/x'),
        ('mongodb+srv://u:secret@db/x', 'mongodb+srv://u:***@db/x'),
        (f'https://lan@shop.vn:{K24}@host/x', 'https://lan@shop.vn:***@host/x'),
        (
            'https://' + 'ghp_' + K24 + ':x-oauth-basic@github.com/a/b',
            'https://ghp_Vq...3BsF:***@github.com/a/b',
        ),
        (
            f'git clone https://{K24}@git.example.com/x.git',
            f'git clone https://{K24_SHOWN}@git.example.com/x.git',
        ),
        (f'https://{K16}@git.example.com/x.git', 'https://***@git.example.com/x.git'),
        (
            'http://a:hunter2@h.vn/x http://b:hunter3@h.vn/y',
            'http://a:***@h.vn/x http://b:***@h.vn/y',
        ),
        ('https://u:hunter2@h.vn/@handle', 'https://u:***@h.vn/@handle'),
        ('mysql://root:pass@db/x', 'mysql://root:***@db/x'),
        ('mysql://root:text@db', 'mysql://root:***@db'),
        ('postgres://u:pass@localhost:5432/x', 'postgres://u:***@localhost:5432/x'),
        ('postgres://u:Pa\\ss1x@db/x', 'postgres://u:***@db/x'),
        ('https:\\/\\/u:p\\/w9@h', 'https:\\/\\/u:***@h'),
        'redis://localhost:6379/0?u=me@x.vn',
        'redis://h/0, user a:b mail me@x.vn',
        'http://x.vn:8080 xem mail a@b.vn',
        'https://x.vn:8080/@handle',
        'https://shopadmin@erp.example.vn/x',
        'https://user:password@example.com',
        'https://user:{pw}@host.example',
    ],
)
table(
    'query strings',
    [
        (
            'https://shop.example/cb?code=' + '4/0AbCd' + 'EfGhIjKl' + '&state=1',
            'https://shop.example/cb?code=***&state=1',
        ),
        (f'https://x.vn/cb?code={K24}', f'https://x.vn/cb?code={K24_SHOWN}'),
        (f'https://x.vn/a?key={K24}&sig=abcdefgh12', f'https://x.vn/a?key={K24_SHOWN}&sig=***'),
        (
            'https://f.example/a.pdf?X-Amz-Signature=b27c90fe4d1586a3',
            'https://f.example/a.pdf?X-Amz-Signature=***',
        ),
        (f'https://x.vn/a#access_token={K24}', f'https://x.vn/a#access_token={K24_SHOWN}'),
        ('?x-amz-security-token=abc&a=1', '?x-amz-security-token=***&a=1'),
        (f'?jwt={K24}&session={H32}', f'?jwt={K24_SHOWN}&session={H32_SHOWN}'),
        '?code=GIAMGIA50',
        'https://shop.vn/sp?id=12&code=FREESHIP50K',
        '?code=BLACKFRIDAY2026',
        '?code=short',
        '?key=thoitrang-nam',
        '?session=sang',
        'https://example.com/path?page=2&sort=new',
    ],
)

# ---- Vietnamese labels ----
vietnamese(
    'Vietnamese labels',
    [
        ('mật khẩu: hunter2', 'mật khẩu: ***'),
        ('Mật khẩu là Hoa@2026', 'Mật khẩu là ***'),
        ('MẬT KHẨU: HOA2026', 'MẬT KHẨU: ***'),
        ('mat khau: hunter2', 'mat khau: ***'),
        ('mat khau la hunter2', 'mat khau la ***'),
        ('mật khẩu=hunter2', 'mật khẩu=***'),
        ('mật khẩu mới: Abc@12345, nhớ đổi lại nhé', 'mật khẩu mới: ***, nhớ đổi lại nhé'),
        ('Mật khẩu mới là Abc@12345.', 'Mật khẩu mới là ***.'),
        ('mật khẩu cũ : abc12345', 'mật khẩu cũ : ***'),
        ('mật khẩu wifi là 88888888', 'mật khẩu wifi là ***'),
        ('Mật khẩu Gmail của shop là Lan#1990', 'Mật khẩu Gmail của shop là ***'),
        ('mật khẩu đăng nhập: 123456', 'mật khẩu đăng nhập: ***'),
        ('mật khẩu: matkhau', 'mật khẩu: ***'),
        ('mật khẩu của em là anhyeuem', 'mật khẩu của em là ***'),
        ('Tài khoản: shop01, mật khẩu: Hoa@2026', 'Tài khoản: shop01, mật khẩu: ***'),
        ('pass: hunter2', 'pass: ***'),
        ('pass wifi là 12345678', 'pass wifi là ***'),
        ('TK: shop01 MK: Hoa@2026', 'TK: shop01 MK: ***'),
        ('mã bí mật: X9k2-77ab', 'mã bí mật: ***'),
        (f'khoá API: {K24}', f'khoá API: {K24_SHOWN}'),
        (f'khóa API là {H32}', f'khóa API là {H32_SHOWN}'),
        (f'Khóa API của shop = {K24}', f'Khóa API của shop = {K24_SHOWN}'),
        ('mã truy cập: VIP2026x', 'mã truy cập: ***'),
        (f'token: {K24}', f'token: {K24_SHOWN}'),
        (f'Token Zalo là {K24}', f'Token Zalo là {K24_SHOWN}'),
        ('mật khẩu: "hoa hồng 2026"', 'mật khẩu: "***"'),
        ('Em gửi anh nhé (mật khẩu: hunter2) ạ', 'Em gửi anh nhé (mật khẩu: ***) ạ'),
        ('{"mật khẩu": "hunter2"}', '{"mật khẩu": "***"}'),
        ('{"mật khẩu": 123456}', '{"mật khẩu": "***"}'),
        ('{"mat_khau": "hunter2"}', '{"mat_khau": "***"}'),
        ('- Mật khẩu: hunter2\n- Email: lan@shop.vn', '- Mật khẩu: ***\n- Email: lan@shop.vn'),
        ('mật khẩu là 2468', 'mật khẩu là ***'),
        ('password là hunter2', 'password là ***'),
        ('mật khẩu là anh!yeu', 'mật khẩu là ***'),
        ('**Mật khẩu:** hunter2', '**Mật khẩu:** ***'),
        ('mật khẩu của tài khoản shop01 là hunter2', 'mật khẩu của tài khoản shop01 là ***'),
        ('mật khẩu đăng nhập trang web là hunter2', 'mật khẩu đăng nhập trang web là ***'),
        ('Đổi mật khẩu thành: hunter2', 'Đổi mật khẩu thành: ***'),
        ('tk admin mk hunter2', 'tk admin mk ***'),
        ('mật khẩu hunter2 nhé', 'mật khẩu *** nhé'),
        ('Mật khẩu:\nhunter2\nxong', 'Mật khẩu:\n***\nxong'),
        ('| Mật khẩu | hunter2 |', '| Mật khẩu | *** |'),
        ('{"log": "x\\nmật khẩu: hunter2\\ny"}', '{"log": "x\\nmật khẩu: ***\\ny"}'),
    ],
)
vietnamese(
    'Vietnamese prose',
    [
        'mật khẩu: không được chia sẻ cho ai',
        'mật khẩu là thông tin quan trọng',
        'mat khau la thong tin quan trong',
        'Quên mật khẩu: bấm vào đây',
        'Mật khẩu: tối thiểu 8 ký tự',
        'Mật khẩu: 8 ký tự trở lên',
        'mật khẩu là 12 ký tự gồm chữ và số',
        'Mật khẩu phải có 6 số',
        'mật khẩu: sai',
        'Mật khẩu: ********',
        'mật khẩu mới: bạn tự đặt nhé',
        'Đổi mật khẩu: vào Cài đặt, chọn Bảo mật',
        'Đổi mật khẩu ở đây: https://shop.vn/doi-mat-khau',
        'Quên mật khẩu gọi Lan: 0901234567',
        'mật khẩu gửi về email: lan@shop.vn',
        'mã đơn: DH12345',
        'Mã đơn hàng là DH20261222001',
        'mã vận đơn: GHN123456789VN',
        'mã giảm giá: TET2026',
        'Mã khách hàng: KH00123',
        'SĐT: 0901234567',
        'Giá: 250.000đ, còn 12 cái',
        'Tổng tiền là 1250000',
        'Ngày giao: 22/12/2026 lúc 09:30',
        'Token: 5000',
        'token bí mật: tôi không nói',
        'Token là đơn vị tính chữ của AI',
        'khoá API: chưa có, anh vào trang Mô hình để thêm',
        'Khóa API là chuỗi ký tự dùng để kết nối',
        'mã bí mật: anh giữ kỹ nhé',
        'Kết quả kiểm thử: pass: 12, fail: 3',
        'PASS: test_2fa_totp',
        'khoá học: Bán hàng 2026',
        'mã truy cập: xem trong thư gửi hôm qua',
        'Số tài khoản: 0123456789, ngân hàng ACB',
        'Mã sản phẩm: AO-THUN-2XL',
        'mk nghĩ là ổn',
        'mk: 250000đ nha',
        'Mật khẩu: 250.000đ/lần đổi',
        'Đổi mật khẩu thành công',
        'mật khẩu 8 ký tự',
        '| Mật khẩu | Vai trò |',
        '{"Mật khẩu": "Nhập mật khẩu"}',
        '{"Mật khẩu": "Tối thiểu 8 ký tự"}',
    ],
)

# ---- command lines ----
table(
    'command lines',
    [
        ('mysql --password hunter2 -h db', 'mysql --password *** -h db'),
        ('mysql --password=s3cr3t! -h db', 'mysql --password=*** -h db'),
        ('mysql --password matkhau -h db', 'mysql --password *** -h db'),
        ('tool --password "my pass word" run', 'tool --password "***" run'),
        ('tool --pass hunter2 --mat-khau=hunter3', 'tool --pass *** --mat-khau=***'),
        (f'tool --token {K24}', f'tool --token {K24_SHOWN}'),
        ('["tool", "--password", "hunter2"]', '["tool", "--password", "***"]'),
        ('curl -u lan:hunter2 https://x.vn', 'curl -u lan:*** https://x.vn'),
        ("curl -s -u 'lan:hun ter2' https://x.vn", "curl -s -u 'lan:***' https://x.vn"),
        ('curl --user lan:hunter2 https://x.vn', 'curl --user lan:*** https://x.vn'),
        ('curl --proxy-user=lan:hunter2 https://x.vn', 'curl --proxy-user=lan:*** https://x.vn'),
        ('curl -U lan:hunter2 https://x.vn', 'curl -U lan:*** https://x.vn'),
        ('curl -ulan:hunter2 https://x.vn', 'curl -ulan:*** https://x.vn'),
        ('curl https://x.vn \\\n  -u lan:hunter2', 'curl https://x.vn \\\n  -u lan:***'),
        ('docker login -u lan -p hunter2 ghcr.io', 'docker login -u lan -p *** ghcr.io'),
        ('curl -H "Accept: a; q=1" -u a:hunter2 x', 'curl -H "Accept: a; q=1" -u a:*** x'),
        'curl https://a.vn -o b; docker run -u 1000:1000 img',
        'curl https://a.vn && docker run -u 1000:1000 -p 80:80 img',
        'docker login --password-stdin',
        'tool --password --verbose',
        'tool --password',
        'Missing the --password flag.',
        'Use --password to sign in.',
        '--password <password>',
        '--password $PW',
        'curl -u lan https://x.vn',
        'curl -u lan:$PW https://x.vn',
        'docker run -u 1000:1000 app',
        'git push -u origin main',
        '--token local',
    ],
)

# ---- text that was cut in the middle ----
table(
    'cut-off text',
    [
        ('{"password": "hunter2-abc', '{"password": "***'),
        ('{"password": "hunter2-abc...', '{"password": "***'),
        ('{\\"password\\": \\"hunter2-abc', '{\\"password\\": \\"***'),
        ('{"password": "hunter2\\', '{"password": "***'),
        ('password="hunter2 abc\nnext line', 'password="***\nnext line'),
        ("password='hunter2 abc\nnext line", "password='***\nnext line"),
        ('{"api_key": "7c41d9e0b2', '{"api_key": "***'),
        (f'access_token="{K24}', f'access_token="{K24_SHOWN}'),
        (f'{{"Authorization": "Bearer {K24}', f'{{"Authorization": "Bearer {K24_SHOWN}'),
        '{"password": "',
        '{"token": "loc',
        '{"sort_key": "nam',
        '{"password',
    ],
)

# ---- time ----
KEY = 'PRIVATE KEY-----'
FRAGMENTS = (
    list('aA1_-. \t\n=:"\'\\@/{[(<$%*\u200b\u0301')
    + ['\r\n', '\U0001f600']
    + ['\\"', '\\\\"', '"\\', '\\n']
    + ['//', '://', '//a:', 'x@', 'u:p@', 'http://', 'http://a', 'http://a:', 'redis://']
    + ['redis://a:', 'https://aaaaaaaaa@', '?key=', '?code=', '&sig=aaaaaaaa']
    + ['AKIA', 'EAA', 'eyJ', 'eyJaaaaaaaaaa.', 'ghp_', 'sk-', 'xoxb-', 'ya29.', '12345678:']
    + ['password', 'password=', 'password : ', 'password="', 'password="\\', '"password": "']
    + ['{"password": {', '\\"password\\": \\"', 'api_key:', '"api_key":-', '- key: ', '"a":']
    + ['"a":"', '"a": 1', '"key": 1+', 'a=b; ', 'A ', 'a-', 'a.b', '1-', '${', '***', '...']
    + ['token=!', 'token=a(', 'token="a \'', 'password=(', 'password=[', '--password a.', 'x&a=']
    + ['authorization:', 'authorization: ', 'Authorization: Bearer ', 'Bearer ', 'Basic ']
    + ['Cookie: a=', 'Cookie: a=b;', '--password ', 'curl -u ', 'curl -u a:', "'authorization: a"]
    + ['mật khẩu', 'mật khẩu ', 'mật khẩu: ', 'mật khẩu là ', 'mật khẩu của ', 'khóa API ']
    + [unicodedata.normalize('NFD', t) for t in ('mật khẩu', 'mật khẩu ', 'mật khẩu: ')]
    + [unicodedata.normalize('NFD', t) for t in ('mật khẩu là ', 'mật khẩu của ', 'khóa API ')]
    + ['-----BEGIN ', '-----BEGIN ' + KEY, '-----BEGIN ' + KEY + '\n', '-----END ' + KEY]
    + [M1 + '\n']
)
TRIGGERS = 'key token pass mật khẩu sk- eyJ :// @ = ? & Authorization Cookie BEGIN '
LAST_LINE = '\nDB_PASSWORD=hunter2'
SMALL = 200_000
LARGE = 1_000_000


def fill(fragment, size):
    return (fragment * (size // len(fragment) + 1))[:size]


def timed(name, text, limit):
    """Time and output for one text. Over the limit it gets two more chances: other programs on
    the machine must not fail this test."""
    best = None
    for _ in range(3):
        started = time.perf_counter()
        out = redact_secrets(text)
        took = time.perf_counter() - started
        best = took if best is None else min(best, took)
        if best < limit:
            break
    check(f'{name}: {len(text)} characters in {best:.2f} s, limit {limit} s', best < limit)
    return best, out


before = len(_fails)
slowest = (0, '')
for fragment in FRAGMENTS:
    timed(repr(fragment), fill(fragment, SMALL), 1)

# 1 MB: ten fragments, 100 KB of each, behind every trigger and in front of a real secret.
for first in range(0, len(FRAGMENTS), 10):
    group = FRAGMENTS[first : first + 10]
    text = TRIGGERS + ''.join(fill(fragment, LARGE // 10) for fragment in group) + LAST_LINE
    took, out = timed(f'group {group!r}', text, 5)
    slowest = max(slowest, (took, repr(group)))
    check(f'secret after {group!r}', out.endswith('DB_PASSWORD=***'))

# Many labels whose values share one far-away end: each must not read the way there again.
LABELS = ['token=!', 'token=f(', 'password=f(', 'password: a', 'mk:a(', 'mật khẩu:a(', 'pass=a(']
LABELS += ['?key=a&x', 'authorization:', 'authorization:a b', 'cookie:', '--password=(', "token='"]
LABELS += ['key="API_KEY" value=(', 'curl -u a', '://a:', 'mật khẩu a(', '<token>', '| mk |']
for label in LABELS:
    for run in (' ', '\t', '\n', '.', '"', "'", '\\', '\\n', '(', '|'):
        text = fill(label, 20_000) + fill(run, 20_000) + 'x'
        timed(f'{label!r}, then a run of {run!r}', text, 0.5)

source = ''.join(p.read_text(encoding='utf-8') for p in sorted(SERVER.glob('ma*.py')))
MIXES = {
    'all fragments mixed': ' '.join(FRAGMENTS[i * 37 % len(FRAGMENTS)] for i in range(400)),
    'Python source': source,
    'JSON records': f'{{"id": 7, "name": "Lan", "api_key": "{K24}", "note": "giao gấp"}}\n',
    'Vietnamese chat': 'Khách hỏi mật khẩu wifi: hunter2, em trả lời giá 250.000đ rồi nhé anh.\n',
}
# The slowest fragments and ordinary text at 1 MB, each alone. Five times the text: linear takes
# 5 times as long, quadratic 25 times. The constant absorbs the noise of very short runs.
MIXES.update({repr(f): f for f in ('token=!', 'password="', 'mk: a ')})
for name, fragment in MIXES.items():
    small, _ = timed(name, fill(fragment, SMALL), 1)
    large, _ = timed(name, fill(fragment, LARGE), 5)
    slowest = max(slowest, (large, name))
    check(f'{name}: {small:.3f} s grew to {large:.3f} s', large < 12 * small + 0.4)
verdict = 'ok  ' if len(_fails) == before else 'FAIL'
print(f'{verdict} time, slowest 1 MB: {slowest[0]:.2f} s, {slowest[1]}')

if _fails:
    print(f'\n{len(_fails)} FAIL')
    sys.exit(1)
print('\nall ok')
