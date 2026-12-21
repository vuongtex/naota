"""Answers one question for the updaters and for anything that must tell "same machine or not":
where is this Naota instance running?

The helpers live here, not in main.py, because `ollama_local.py` needs them and main.py imports
ollama_local: putting them in main.py would create an import cycle. Three cycles are already broken
with function-level imports (see .github/workflows/ci.yml) and a fourth would undo that work.

Older callers keep working through the thin `_deploy_mode` / `_host_platform` wrappers in main.py."""

import os
import socket
import struct
import sys

OFFICIAL_IMAGE = 'ghcr.io/vuongtex/naota'

# Linux publishes the container's routing table at this path.
_ROUTE_TABLE = '/proc/net/route'
# Hex value meaning "no address": a default-route destination, or a row without a gateway.
_ANY_ADDRESS = '00000000'


def deploy_mode() -> str:
    """Returns docker, windows or native.

    The answer drives how Naota updates itself and also whether it shares a physical machine with
    whatever service it is talking to."""
    if os.path.exists('/.dockerenv') or os.getenv('NAOTA_STATE_DIR', '').startswith('/data'):
        return 'docker'
    if os.name == 'nt':
        return 'windows'
    return 'native'


def image_source() -> str:
    """The registry this Docker image was published to.

    The release workflow stamps it in (Dockerfile ARG NAOTA_IMAGE_SOURCE). An image built anywhere
    else leaves it empty, and neither a pull nor Watchtower will ever find a newer version of it."""
    return os.getenv('NAOTA_IMAGE_SOURCE', '').strip()


def _default_gateway(lines) -> str:
    """Dotted IP of the default route's gateway in the given routing-table rows, else ''."""
    for text in lines:
        fields = text.split()
        is_default = len(fields) > 2 and fields[1] == _ANY_ADDRESS
        if is_default and fields[2] != _ANY_ADDRESS:
            # Linux writes the gateway as a little-endian hex integer.
            return socket.inet_ntoa(struct.pack('<L', int(fields[2], 16)))
    return ''


def docker_gateway() -> str:
    """IP of the HOST machine as reached from inside the container.

    Empty outside Docker, or when the routing table cannot be read.

    Never assume 172.17.0.1. That is the gateway of Docker's DEFAULT bridge (docker0) and is only
    right for a bare `docker run`. The install guide uses docker-compose, which gives every project
    its OWN network, handed out from 172.18.0.0/16 upward since docker0 already owns 172.17. So for
    nearly every Naota install 172.17.0.1 is the WRONG address and a connection to it fails.

    On that bridge the container's default route passes through the host, so reading the route
    yields the correct address on each machine rather than a guess."""
    if deploy_mode() != 'docker':
        return ''
    try:
        with open(_ROUTE_TABLE, encoding='utf-8') as table:
            _header, *body = table.readlines()
        return _default_gateway(body)
    except (struct.error, ValueError, OSError):
        return ''


def host_platform() -> str:
    """windows, mac or linux: the real platform under Naota, so the UI can label it correctly.

    A Mac also reports the 'native' deploy mode, yet it has no systemd, hence this separate answer."""
    if os.name == 'nt':
        return 'windows'
    return 'mac' if sys.platform == 'darwin' else 'linux'
