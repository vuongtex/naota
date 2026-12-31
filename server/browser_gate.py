"""The way out for a browser that runs Chrome extensions: the public Internet, never this machine.

An extension's own code can call any address, and a name on the web may point at 127.0.0.1, so
judging addresses by their text is not enough. Chromium therefore sends everything through this small
SOCKS5 proxy (RFC 1928). It looks the name up itself, judges the resulting address, and connects to
exactly that one, so the answer cannot change in between.
"""

from __future__ import annotations

import asyncio
import contextlib
import socket
import struct

import ip_safety

_CONNECT_S = 10
_CHUNK = 64 * 1024
_OK, _FAILED, _REFUSED, _UNSUPPORTED = 0, 1, 2, 7


def allowed(address: str, port: int) -> bool:
    return ip_safety.is_public_ip(address)


class Gate:
    def __init__(self, naota_port: int):
        self.port = 0
        self._naota_port = int(naota_port or 0)
        self._server: asyncio.Server | None = None
        self._links: set = set()

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._serve, '127.0.0.1', 0)
        self.port = self._server.sockets[0].getsockname()[1]

    async def close(self) -> None:
        if self._server is not None:
            self._server.close()
        for link in list(self._links):
            link.cancel()

    async def _serve(self, reader, writer) -> None:
        link = asyncio.current_task()
        self._links.add(link)
        far = None
        try:
            host, port = await asyncio.wait_for(self._request(reader, writer), _CONNECT_S)
            code, far = await self._connect(host, port) if host else (_UNSUPPORTED, None)
            writer.write(bytes((5, code, 0, 1)) + bytes(6))
            await writer.drain()
            if far:
                await asyncio.gather(self._copy(reader, far[1]), self._copy(far[0], writer))
        except (OSError, asyncio.IncompleteReadError, asyncio.TimeoutError, ValueError):
            pass
        finally:
            self._links.discard(link)
            for end in (writer, far[1] if far else None):
                if end is not None:
                    end.close()

    @staticmethod
    async def _request(reader, writer) -> tuple:
        """(host, port) the browser asks for; host is '' for anything but a TCP connection."""
        version, methods = await reader.readexactly(2)
        if version != 5:
            raise ValueError('not SOCKS5')
        await reader.readexactly(methods)
        writer.write(b'\x05\x00')
        _version, command, _reserved, kind = await reader.readexactly(4)
        if kind == 1:
            host = socket.inet_ntop(socket.AF_INET, await reader.readexactly(4))
        elif kind == 4:
            host = socket.inet_ntop(socket.AF_INET6, await reader.readexactly(16))
        else:
            size = (await reader.readexactly(1))[0]
            host = (await reader.readexactly(size)).decode('ascii')
        (port,) = struct.unpack('>H', await reader.readexactly(2))
        return (host if command == 1 else ''), port

    async def _connect(self, host: str, port: int) -> tuple:
        """(SOCKS reply code, (reader, writer) or None)."""
        if port == self._naota_port:
            return _REFUSED, None
        found = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
        addresses = list(dict.fromkeys(entry[4][0] for entry in found))
        if not all(allowed(address, port) for address in addresses):
            return _REFUSED, None
        for address in addresses:
            with contextlib.suppress(OSError, asyncio.TimeoutError):
                far = await asyncio.wait_for(asyncio.open_connection(address, port), _CONNECT_S)
                ours, theirs = (far[1].get_extra_info(name)[0] for name in ('sockname', 'peername'))
                # This machine's own public address: only what it serves to the whole web.
                if ours == theirs and port not in (80, 443) and ip_safety.is_public_ip(address):
                    far[1].close()
                    return _REFUSED, None
                return _OK, far
        return _FAILED, None

    @staticmethod
    async def _copy(source, target) -> None:
        with contextlib.suppress(OSError):
            while chunk := await source.read(_CHUNK):
                target.write(chunk)
                await target.drain()
        with contextlib.suppress(OSError, RuntimeError):
            target.write_eof()
