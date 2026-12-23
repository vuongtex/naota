"""Where a request really comes from, when proxies stand in front of the app.

Every hop may claim who came before it. A claim is worth something only when
the hop making it is one we trust, so we walk back from the connection itself
and stop at the first hop we do not know.
"""
import ipaddress

UA_CHARS = 200

# https://www.cloudflare.com/ips/ - shipped with the code, never fetched. A
# missing range only makes the answer Cloudflare's own address (H13).
CLOUDFLARE = tuple(ipaddress.ip_network(net) for net in (
    "173.245.48.0/20 103.21.244.0/22 103.22.200.0/22 103.31.4.0/22 141.101.64.0/18 "
    "108.162.192.0/18 190.93.240.0/20 188.114.96.0/20 197.234.240.0/22 198.41.128.0/17 "
    "162.158.0.0/15 104.16.0.0/13 104.24.0.0/14 172.64.0.0/13 131.0.72.0/22 "
    "2400:cb00::/32 2606:4700::/32 2803:f800::/32 2405:b500::/32 2405:8100::/32 "
    "2a06:98c0::/29 2c0f:f248::/32").split())
# Not ipaddress.is_private: that also covers the documentation ranges and more.
OUR_SIDE = tuple(ipaddress.ip_network(net) for net in (
    "127.0.0.0/8 ::1/128 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 fc00::/7").split())


def parse(text):
    """An address object (IPv4 taken out of its IPv6 wrapping), or None."""
    try:
        address = ipaddress.ip_address(str(text or "").strip().split("%")[0])
    except ValueError:
        return None
    return getattr(address, "ipv4_mapped", None) or address


def _within(address, networks):
    return any(address in net for net in networks if net.version == address.version)


def real_ip(request):
    """The client address as text; "" when the connection has none."""
    peer = getattr(request, "client", None)
    hop = parse(peer.host if peer else "")
    if hop is None:
        return ""
    headers = request.headers

    def claimed(name):
        # A header sent twice is joined, so a forged extra copy cannot hide.
        many = getattr(headers, "getlist", None)
        return ",".join(many(name)) if many else headers.get(name) or ""

    chain = claimed("x-forwarded-for") or claimed("x-real-ip")
    chain = chain.split(",") if chain.strip() else []
    while chain and _within(hop, OUR_SIDE):
        before = parse(chain.pop())
        if before is None:
            return str(hop)
        hop = before
    # A loopback hop with nobody before it is cloudflared on this machine.
    if hop.is_loopback or _within(hop, CLOUDFLARE):
        hop = parse(claimed("cf-connecting-ip")) or hop
    return str(hop)


def user_agent(request):
    return (request.headers.get("user-agent") or "")[:UA_CHARS]


def network_of(address):
    """The block that counts as "the same network": /24 for IPv4, /64 for IPv6."""
    bits = 24 if address.version == 4 else 64
    return str(ipaddress.ip_network((address, bits), strict=False))
