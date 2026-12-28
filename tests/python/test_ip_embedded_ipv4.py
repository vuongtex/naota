"""Link guards judge IPv6 addresses that carry an IPv4 by that IPv4.

    python tests/run.py ip_embedded_ipv4

On a NAT64/DNS64 network `64:ff9b::a9fe:a9fe` reaches 169.254.169.254 (cloud metadata) and `64:ff9b::7f00:1`
reaches 127.0.0.1, yet Python's `is_global` reads both as public. Every guard that refuses a link pointing into
the machine must block them, and must still let a public site behind NAT64 through.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import ipaddress
import random
import sys

import ip_safety  # noqa: E402
import packs_fetch  # noqa: E402
import webhook_app, webhook_net  # noqa: E402
import oauth_mcp  # noqa: E402

_fails = []


def check(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        _fails.append(name)


INSIDE = [
    '127.0.0.1',
    '10.0.0.5',
    '169.254.169.254',
    '::ffff:127.0.0.1',  # IPv4-mapped
    '::ffff:0:a00:1',  # IPv4-translated 10.0.0.1
    '64:ff9b::7f00:1',  # NAT64 127.0.0.1
    '64:ff9b::a9fe:a9fe',  # NAT64 metadata
    '64:ff9b::c0a8:101',  # NAT64 192.168.1.1
    '::127.0.0.1',  # IPv4-compatible
    '2002:a9fe:a9fe::1',  # 6to4 metadata
    '64:ff9b:1:ac14:3:700::',  # local-use NAT64 /48 172.20.3.7
    'fe80::1%eth0',
    '::1',
    'not-an-ip',
    '',
]
PUBLIC = ['8.8.8.8', '1.1.1.1', '64:ff9b::808:808', '2606:4700:4700::1111', '2001:4860:4860::8888']

for a in INSIDE:
    check(f'inside: {a!r}', not ip_safety.is_public_ip(a))
    check(f'packs_fetch blocks {a!r}', packs_fetch._dia_chi_cam(a))
    check(f'oauth_mcp refuses {a!r}', not oauth_mcp._is_public_address(a))
for a in PUBLIC:
    check(f'public: {a}', ip_safety.is_public_ip(a))
    check(f'packs_fetch allows {a}', not packs_fetch._dia_chi_cam(a))
    check(f'webhook allows {a}', not webhook_net.blocked_by_default(a, webhook_app._inner_v4))

for a in ('64:ff9b::7f00:1', '64:ff9b::ac1f:909', '64:ff9b::6440:1', '2002:c0a8:3207::1'):
    check(f'webhook blocks {a}', webhook_net.blocked_by_default(a, webhook_app._inner_v4))
# Metadata stays refused even when the webhook is allowed to reach the LAN.
for a in ('64:ff9b::a9fe:a9fe', '::ffff:169.254.169.254', '2002:a9fe:a9fe::1'):
    check(f'webhook metadata floor {a}', webhook_net.always_blocked(a, webhook_app._inner_v4))
check(
    'webhook LAN through NAT64 is not the metadata floor',
    not webhook_net.always_blocked('64:ff9b::c0a8:101', webhook_app._inner_v4),
)

check('unwrap NAT64', str(ip_safety.unwrap_ipv4('64:ff9b::808:808')) == '8.8.8.8')
check('embedded of garbage is empty', ip_safety.embedded_ipv4s('nope') == [])

# ---- what is read as an address ----
for a in [
    None,
    '1.1.1',
    'localhost',
    '::1/128',
    '8.8.8.8:80',
    '010.0.0.1',
    '0x08080808',
    '134744072',
    134744072,
    b'\x08\x08\x08\x08',
    True,
    ['8.8.8.8'],
    ipaddress.ip_interface('8.8.8.8/24'),
    '8.8.8.8%eth0',
    '[8.8.8.8]',
    '[[::1]]',
    '2606:4700::1%',
]:
    try:
        ip_safety.unwrap_ipv4(a)
        refused = False
    except ValueError:
        refused = True
    check(
        f'not an address: {a!r}',
        refused and ip_safety.is_public_ip(a) is False and ip_safety.embedded_ipv4s(a) == [],
    )
for a in [
    ' 8.8.8.8 ',
    '2606:4700::1%eth0',
    '[2606:4700::1]',
    '2606:4700::ABCD',
    ipaddress.ip_address('8.8.8.8'),
    ipaddress.ip_address('2606:4700::1%eth0'),
]:
    check(f'read as an address: {a!r}', ip_safety.is_public_ip(a) is True)
check('the scope id is dropped', str(ip_safety.unwrap_ipv4('fe80::1%12')) == 'fe80::1')
check(
    'the scope id is dropped from a list',
    [str(x) for x in ip_safety.embedded_ipv4s(ipaddress.ip_address('fe80::1%eth0'))] == ['fe80::1'],
)

# ---- both ends of every reserved block, written out again on purpose ----
BLOCKS = """
    0.0.0.0/8 10.0.0.0/8 100.64.0.0/10 127.0.0.0/8 169.254.0.0/16 172.16.0.0/12 192.0.0.0/24
    192.0.2.0/24 192.88.99.0/24 192.168.0.0/16 198.18.0.0/15 198.51.100.0/24 203.0.113.0/24
    224.0.0.0/4 240.0.0.0/4
    ::/128 ::1/128 64:ff9b:1::/48 100::/64 100:0:0:1::/64 2001::/23 2001:db8::/32 3fff::/20
    5f00::/16 fc00::/7 fe80::/10 fec0::/10 ff00::/8
""".split()
for block in BLOCKS:
    net = ipaddress.ip_network(block)
    check(
        f'not public: both ends of {block}',
        not ip_safety.is_public_ip(net[0]) and not ip_safety.is_public_ip(str(net[-1])),
    )
for a in """
    9.255.255.255 11.0.0.0 100.63.255.255 100.128.0.0 172.15.255.255 172.32.0.0 198.20.0.0
    223.255.255.255 93.184.216.34 151.101.1.1 192.31.196.1 192.52.193.1 192.175.48.1 2620:4f:8000::1
    ::ffff:8.8.8.8 ::ffff:0:808:808 ::8.8.8.8 2002:808:808::1 2606:4700::5efe:808:808
""".split():
    check(f'public: {a}', ip_safety.is_public_ip(a))
for a in """
    224.0.0.251 ff02::1 ff0e::1 fec0::1 192.88.99.1 192.0.0.9 3fff::1 5f00::1 4000::1 ::2 ::ffff
    64:ff9b::e000:fb 2002:e000:fb::1 64:ff9b:1:808:8:800:: 2606:4700::5efe:a9fe:a9fe
    2606:4700::200:5efe:a00:1 fe80::5efe:808:808 2002:808:808::5efe:a00:1
    2001:0:808:808:8000:63bf:f7f7:f7f7
""".split():
    check(f'not public: {a}', not ip_safety.is_public_ip(a))

# ---- the exact list a guard with its own rules gets ----
TEREDO = '2001:0:4136:e378:8000:63bf:3fff:fdd2'
for a, want in {
    '8.8.8.8': '8.8.8.8',
    '::ffff:169.254.169.254': '169.254.169.254',
    '64:ff9b::808:808': '8.8.8.8',
    '::ffff:0:808:808': '8.8.8.8',
    '::8.8.8.8': '::808:808 8.8.8.8',
    '::1': '::1',
    '2606:4700::1': '2606:4700::1',
    '2002:a9fe:a9fe::1': '2002:a9fe:a9fe::1 169.254.169.254',
    TEREDO: f'{TEREDO} 65.54.227.120 192.0.2.45',
    '2606:4700::5efe:a9fe:a9fe': '2606:4700::5efe:a9fe:a9fe 169.254.169.254',
}.items():
    got = ip_safety.embedded_ipv4s(a)
    check(f'listed for {a}', set(got) == {ipaddress.ip_address(x) for x in want.split()})
# 192.0.2.33 in the four layouts of RFC 6052, below the local prefix.
for a in (
    '64:ff9b:1:c000:2:2100::',
    '64:ff9b:1:c0:0:221::',
    '64:ff9b:1:0:c0:2:2100:0',
    '64:ff9b:1::c000:221',
):
    listed = [str(x) for x in ip_safety.embedded_ipv4s(a)]
    check(f'local NAT64 reading of {a}', '192.0.2.33' in listed and len(listed) == 5)

rng = random.Random(6052)
wrong = []
for _ in range(3000):
    inner = ipaddress.IPv4Address(rng.randrange(0x10000, 1 << 32))
    want = ip_safety.is_public_ip(inner)
    wrapped = [prefix | int(inner) for prefix in (0xFFFF << 32, 0xFFFF << 48, 0, 0x64FF9B << 96)]
    wrapped.append(0x2002 << 112 | int(inner) << 80 | 1)
    wrong += [n for n in wrapped if ip_safety.is_public_ip(ipaddress.IPv6Address(n)) != want]
check('wrapping an IPv4 never changes the answer', not wrong)

if _fails:
    print(f'\n{len(_fails)} FAIL')
    sys.exit(1)
print('\nall ok')
