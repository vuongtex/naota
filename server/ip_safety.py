"""Whether an address resolved for a link is on the public Internet, seeing through IPv6 forms that carry an IPv4.

`ipaddress.is_global` judges an IPv6 address as itself. On a NAT64/DNS64 network `64:ff9b::a9fe:a9fe` delivers to
169.254.169.254 (the cloud metadata service) and `64:ff9b::7f00:1` to 127.0.0.1, yet both read as global, as does the
IPv4-compatible `::127.0.0.1`. Every guard that refuses a link pointing into the machine or the home network reads the
address through `is_public_ip` so these forms are judged by the IPv4 they carry.
"""

# NAOTA reads every IPv6 address as its 16 raw bytes and asks a short list of questions about it: is it one of the
# /96 wrappers whose tail IS an IPv4, is it 6to4 or Teredo (the stdlib answers those), is it the old IPv4-compatible
# form, and does it sit in the local-use NAT64 block where the IPv4 position depends on a prefix length we cannot see.
# For the last case every allowed prefix length is tried, so a guard sees all IPv4s the address could reach.
from __future__ import annotations

import ipaddress

# /96 wrappers whose last four bytes are the IPv4 itself:
# RFC 4291 IPv4-mapped `::ffff:a.b.c.d`, RFC 6145 IPv4-translated `::ffff:0:a.b.c.d`,
# RFC 6052 NAT64 well-known prefix `64:ff9b::a.b.c.d`.
_TAIL_IS_IPV4 = (
    ipaddress.ip_network('::ffff:0:0/96'),
    ipaddress.ip_network('::ffff:0:0:0/96'),
    ipaddress.ip_network('64:ff9b::/96'),
)
# RFC 4291 IPv4-compatible `::a.b.c.d` (deprecated, still routed by some stacks).
_IPV4_COMPATIBLE = ipaddress.ip_network('::/96')
# RFC 8215 local-use NAT64 block. The operator picks the prefix length, and the address does not say which.
_LOCAL_NAT64 = ipaddress.ip_network('64:ff9b:1::/48')
_LOCAL_NAT64_PREFIX_BITS = (48, 56, 64, 96)

# RFC 6052 section 2.2: bits 64 to 71 (byte 8, the "u" octet) never hold address bits.
_U_OCTET = 8


def _ipv4_after_prefix(ip: ipaddress.IPv6Address, prefix_bits: int) -> ipaddress.IPv4Address:
    """Pick the four IPv4 bytes RFC 6052 places right after a `prefix_bits`-long NAT64 prefix."""
    raw = ip.packed
    if prefix_bits == 96:
        # The /96 layout puts the IPv4 in the final four bytes, past the u octet already.
        return ipaddress.IPv4Address(raw[12:16])
    # Drop the reserved u octet, then the IPv4 starts at the byte where the prefix ends.
    usable = raw[:_U_OCTET] + raw[_U_OCTET + 1:]
    start = prefix_bits // 8
    return ipaddress.IPv4Address(usable[start:start + 4])


def _parse(addr):
    if isinstance(addr, (ipaddress.IPv4Address, ipaddress.IPv6Address)):
        return addr
    text = str(addr or '').strip().strip('[]')
    host, _sep, _zone = text.partition('%')
    return ipaddress.ip_address(host)


def unwrap_ipv4(addr):
    """The IPv4 address an IPv4-mapped, IPv4-translated or NAT64 well-known-prefix IPv6 address stands for;
    the address itself otherwise. Raises ValueError for text that is not an address."""
    ip = _parse(addr)
    if ip.version == 6 and any(ip in wrapper for wrapper in _TAIL_IS_IPV4):
        return ipaddress.IPv4Address(ip.packed[12:16])
    return ip


def ipv4_readings(addr) -> list:
    """The unwrapped address plus every IPv4 it carries as 6to4, Teredo, IPv4-compatible or local-use NAT64."""
    ip = unwrap_ipv4(addr)
    if ip.version == 4:
        return [ip]
    found = [ip]
    six_to_four = ip.sixtofour
    if six_to_four is not None:
        found.append(six_to_four)
    teredo_pair = ip.teredo
    if teredo_pair is not None:
        found += list(teredo_pair)
    # `::` and `::1` sit inside ::/96 too; only an address past the first 16 bits carries an IPv4.
    if ip in _IPV4_COMPATIBLE and int(ip) > 0xFFFF:
        found.append(_ipv4_after_prefix(ip, 96))
    if ip in _LOCAL_NAT64:
        found += [_ipv4_after_prefix(ip, bits) for bits in _LOCAL_NAT64_PREFIX_BITS]
    return found


def is_public_ip(addr) -> bool:
    """True only for a global address whose every embedded IPv4 is global too. Text that is not an address is
    not public."""
    try:
        readings = ipv4_readings(addr)
    except ValueError:
        return False
    return all(one.is_global for one in readings)


def embedded_ipv4s(addr) -> list:
    """`ipv4_readings` for guards with their own rules (private ranges, metadata): the address and what it carries.
    Empty for text that is not an address."""
    try:
        return ipv4_readings(addr)
    except ValueError:
        return []
