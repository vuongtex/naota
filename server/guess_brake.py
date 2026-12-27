"""A brake on password guessing that is spread over many networks.

owner_auth locks one address after a few wrong tries. Somebody with hundreds of addresses never meets that
lock, so wrong tries from strangers are also counted together. Past CROWD of them within SPAN seconds, tries
from networks this server does not know take turns, one per GAP seconds, and a try that would wait longer than
PATIENCE is turned away. A network that holds a living session keeps signing in as usual, so the owner at home
or in the shop never queues behind a stranger."""

import collections
import threading
import time

import client_address

CROWD, SPAN = 40, 600
GAP, PATIENCE = 2.0, 10.0


def key_of(ip):
    """What the per-address lock counts: an IPv6 user owns a whole /64, so changing the tail is no new visitor."""
    address = client_address.parse(ip)
    if address is None or address.version == 4:
        return str(ip or "?") if address is None else str(address)
    return client_address.network_of(address)


def _network(ip):
    address = client_address.parse(ip)
    return client_address.network_of(address) if address else ""


def is_known(ip, devices):
    """True when a signed-in device lives on the same network."""
    here = _network(ip)
    return bool(here) and any(here in (_network(d.get("ip")), _network(d.get("last_ip"))) for d in devices)


class CrowdBrake:
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._wrong = collections.deque(maxlen=CROWD)
        self._next = 0.0

    def wrong(self):
        """One wrong try by a stranger."""
        with self._lock:
            self._wrong.append(self._clock())

    def turn(self):
        """Seconds a stranger waits before this try is looked at; None when the queue is full."""
        with self._lock:
            now = self._clock()
            if len(self._wrong) < CROWD or now - self._wrong[0] > SPAN:
                return 0.0
            start = max(now, self._next)
            if start - now > PATIENCE:
                return None
            self._next = start + GAP
            return start - now

    def clear(self):
        with self._lock:
            self._wrong.clear()
            self._next = 0.0
