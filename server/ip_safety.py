"""Is an address on the public Internet, or does it lead back into this machine or network?

Links come from customers, web pages and model output, so every resolved address is judged here
before NAOTA connects. The reserved blocks are written out below instead of asking `ipaddress` for
`is_global` and friends, because those answers change between Python versions.

An IPv6 address may carry an IPv4 that a gateway on the way connects to (NAT64, 6to4 and others).
Such an address is only as safe as the IPv4 inside it.
"""

import ipaddress

_V4 = ipaddress.IPv4Address
_V6 = ipaddress.IPv6Address

_INSIDE_V4 = [
    ipaddress.IPv4Network(block)
    for block in (
        '0.0.0.0/8',  # this network, RFC 791
        '10.0.0.0/8',  # private, RFC 1918
        '100.64.0.0/10',  # carrier NAT, RFC 6598
        '127.0.0.0/8',  # loopback, RFC 1122
        '169.254.0.0/16',  # link-local and cloud metadata, RFC 3927
        '172.16.0.0/12',  # private, RFC 1918
        '192.0.0.0/24',  # IETF protocol use, RFC 6890
        '192.0.2.0/24',  # documentation, RFC 5737
        '192.88.99.0/24',  # old 6to4 relay, RFC 7526
        '192.168.0.0/16',  # private, RFC 1918
        '198.18.0.0/15',  # benchmarks, RFC 2544
        '198.51.100.0/24',  # documentation, RFC 5737
        '203.0.113.0/24',  # documentation, RFC 5737
        '224.0.0.0/4',  # multicast, RFC 5771
        '240.0.0.0/4',  # reserved and broadcast, RFC 1112 and 919
    )
]

# The only IPv6 space handed out for global unicast. Outside it nothing is public, listed below or
# not.
_GLOBAL_V6 = ipaddress.IPv6Network('2000::/3')

_INSIDE_V6 = [
    ipaddress.IPv6Network(block)
    for block in (
        '::/128',  # unspecified, RFC 4291
        '::1/128',  # loopback, RFC 4291
        '64:ff9b:1::/48',  # local NAT64, RFC 8215
        '100::/64',  # discard, RFC 6666
        '100:0:0:1::/64',  # dummy prefix, IANA registry
        '2001::/23',  # IETF protocol use, Teredo included, RFC 2928
        '2001:db8::/32',  # documentation, RFC 3849
        '3fff::/20',  # documentation, RFC 9637
        '5f00::/16',  # SRv6 segment ids, RFC 9602
        'fc00::/7',  # unique local, RFC 4193
        'fe80::/10',  # link-local, RFC 4291
        'fec0::/10',  # old site-local, RFC 3879
        'ff00::/8',  # multicast, RFC 4291
    )
]

# Forms that are nothing but another spelling of the IPv4 in their last 32 bits.
_WRAPPERS = [
    ipaddress.IPv6Network(block)
    for block in (
        '::ffff:0:0/96',  # mapped, RFC 4291
        '::ffff:0:0:0/96',  # translated, RFC 2765
        '64:ff9b::/96',  # NAT64, RFC 6052
    )
]
_COMPATIBLE = ipaddress.IPv6Network('::/96')  # RFC 4291
_SIX_TO_FOUR = ipaddress.IPv6Network('2002::/16')  # RFC 3056
_TEREDO = ipaddress.IPv6Network('2001::/32')  # RFC 4380
_LOCAL_NAT64 = ipaddress.IPv6Network('64:ff9b:1::/48')  # RFC 8215
# Prefix length -> bytes that hold the IPv4, RFC 6052 section 2.2. The address does not tell which.
_NAT64_BYTES = {
    48: (6, 7, 9, 10),
    56: (7, 9, 10, 11),
    64: (9, 10, 11, 12),
    96: (12, 13, 14, 15),
}
_ISATAP_MARKS = (0x00005EFE, 0x02005EFE)  # bits 64 to 95, RFC 5214


def _parse(addr):
    """The address object without scope id. ValueError when `addr` is not an address."""
    # Exact types: the Interface classes inherit from the address ones but describe a network.
    if type(addr) is _V4:
        return addr
    if type(addr) is _V6:
        return _V6(int(addr))
    if not isinstance(addr, str):  # ipaddress would read an int or bytes as an address
        raise ValueError('not an IP address')
    text = addr.strip()
    if text.startswith('[') and text.endswith(']'):
        ip = _V6(text[1:-1])
    else:
        ip = ipaddress.ip_address(text)
    return _V6(int(ip)) if ip.version == 6 else ip


def _in_any(ip, networks) -> bool:
    return any(ip in network for network in networks)


def _is_compatible(ip) -> bool:
    # Up to ::ffff the last bits are plain small numbers (`::1` is loopback), not an IPv4.
    return ip in _COMPATIBLE and int(ip) > 0xFFFF


def _carried_ipv4s(ip):
    """Yield every IPv4 that some gateway could read out of this IPv6 address."""
    bits = int(ip)

    def ipv4_at(value, shift=0):
        return _V4((value >> shift) & 0xFFFFFFFF)

    if _in_any(ip, _WRAPPERS) or _is_compatible(ip):
        yield ipv4_at(bits)
    if ip in _SIX_TO_FOUR:
        yield ipv4_at(bits, 80)
    if ip in _TEREDO:
        yield ipv4_at(bits, 64)  # server
        yield ipv4_at(~bits)  # client, stored inverted
    if ip in _LOCAL_NAT64:
        for places in _NAT64_BYTES.values():
            yield _V4(bytes(ip.packed[i] for i in places))
    if (bits >> 32) & 0xFFFFFFFF in _ISATAP_MARKS:
        yield ipv4_at(bits)


def is_public_ip(addr) -> bool:
    """True only when the address and every IPv4 it carries are globally routable."""
    try:
        ip = _parse(addr)
    except ValueError:
        return False
    if ip.version == 4:
        return not _in_any(ip, _INSIDE_V4)
    # In a wrapper or a compatible address the IPv6 part says nothing about the destination.
    outer_ok = (
        _in_any(ip, _WRAPPERS)
        or _is_compatible(ip)
        or (ip in _GLOBAL_V6 and not _in_any(ip, _INSIDE_V6))
    )
    return outer_ok and not any(_in_any(v4, _INSIDE_V4) for v4 in _carried_ipv4s(ip))


def embedded_ipv4s(addr) -> list:
    """The addresses that a guard with its own rules must judge. Empty for a non-address."""
    try:
        ip = _parse(addr)
    except ValueError:
        return []
    if ip.version == 4:
        return [ip]
    carried = list(_carried_ipv4s(ip))
    # Callers ask each item `is_reserved`, which would refuse a public site behind NAT64 for its
    # wrapper.
    return carried if _in_any(ip, _WRAPPERS) else [ip, *carried]


def unwrap_ipv4(addr):
    """The IPv4 inside a mapped, translated or NAT64 address, otherwise the address itself."""
    ip = _parse(addr)
    if ip.version == 6 and _in_any(ip, _WRAPPERS):
        return next(_carried_ipv4s(ip))
    return ip
