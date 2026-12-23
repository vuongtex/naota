"""The only way out for the owner's browser: a small SOCKS5 server inside NAOTA.

Every connection of every page, frame, worker, popup, redirect and web socket
passes here, and the name is looked up here, so a strange domain that points
back at this machine is judged by where it really leads. If this gate stops,
pages lose the network instead of losing the protection. Where the machine
itself needs a proxy to get out, the gate goes through it, after the same check.
"""
from __future__ import annotations

import asyncio
import base64
import ipaddress
import socket
import struct
from typing import Callable
from urllib.parse import unquote, urlsplit

METADATA = {ipaddress.ip_address(a) for a in ("169.254.169.254", "fd00:ec2::254", "100.100.100.200")}
METADATA_NAMES = {"metadata.google.internal"}
CONNECT_SECONDS = 20.0
STAGGER_SECONDS = 0.25  # RFC 8305 suggests this wait before trying the next address
LOOKUP_SECONDS = 5.0  # behind a proxy names often cannot be looked up here; one try of the system's resolver lasts this long
CHUNK = 65536


def plain_ip(text: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    address = ipaddress.ip_address(text.partition("%")[0])
    return getattr(address, "ipv4_mapped", None) or address


def is_this_machine(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """An address belongs to this machine when a socket can be bound to it."""
    if address.is_loopback or address.is_unspecified or (address.version == 4 and int(address) >> 24 == 0):
        return True
    family = socket.AF_INET if address.version == 4 else socket.AF_INET6
    try:
        with socket.socket(family, socket.SOCK_STREAM) as probe:
            probe.bind((str(address), 0))
        return True
    except OSError:
        return False


class Blocked(OSError):
    pass


class ProxyFailed(OSError):
    """The machine's proxy did not let us through; carries the browser-style name."""


class Gate:
    def __init__(self, closed_ports: Callable[[], set[int]], proxy: Callable[[str], str | None] = lambda address: None) -> None:
        """Both are asked at every connection: NAOTA's own port may change, and so may the machine's proxy."""
        self._closed_ports, self._proxy = closed_ports, proxy
        self._server: asyncio.AbstractServer | None = None
        self._tasks: set[asyncio.Task] = set()
        self.port = 0
        self.failures: dict[str, str] = {}  # host -> why the last try failed

    async def open(self) -> None:
        self._server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]

    async def close(self) -> None:
        if self._server:
            self._server.close()
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        self._tasks.add(task)
        other: asyncio.StreamWriter | None = None
        try:
            host, port = await asyncio.wait_for(self._greet(reader, writer), CONNECT_SECONDS)
            answer = 0
            try:
                far_reader, other = await asyncio.wait_for(self._connect(host, port), CONNECT_SECONDS)
                self.failures.pop(host, None)
            except (OSError, asyncio.TimeoutError, ValueError) as error:
                answer, why = _explain(error)
                if len(self.failures) > 200:
                    self.failures.clear()
                self.failures[host] = why
            writer.write(b"\x05" + bytes([answer]) + b"\x00\x01" + bytes(6))
            await writer.drain()
            if other:
                await self._join(reader, writer, far_reader, other)
        except (OSError, asyncio.IncompleteReadError, asyncio.TimeoutError, ValueError, asyncio.CancelledError):
            pass  # a broken or refused connection is the page's business
        finally:
            self._tasks.discard(task)
            for end in (writer, other):
                if end:
                    end.close()

    @staticmethod
    async def _greet(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> tuple[str, int]:
        version, count = await reader.readexactly(2)
        if version != 5:
            raise ValueError("not SOCKS5")
        await reader.readexactly(count)
        writer.write(b"\x05\x00")
        _version, command, _reserved, kind = await reader.readexactly(4)
        if kind == 1:
            host = socket.inet_ntop(socket.AF_INET, await reader.readexactly(4))
        elif kind == 4:
            host = socket.inet_ntop(socket.AF_INET6, await reader.readexactly(16))
        elif kind == 3:
            host = (await reader.readexactly((await reader.readexactly(1))[0])).decode("ascii", "replace")
        else:
            raise ValueError("unknown address kind")
        port = struct.unpack("!H", await reader.readexactly(2))[0]
        if command != 1:
            raise ValueError("only CONNECT")
        return host.lower().rstrip("."), port

    async def _connect(self, host: str, port: int) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        if host in METADATA_NAMES:
            raise Blocked
        way_out = await self._way_out(host, port)
        try:
            addresses = await self._look_up(host, port, LOOKUP_SECONDS if way_out else None)
        except (OSError, UnicodeError, asyncio.TimeoutError):
            if not way_out:
                raise
            addresses = []  # the proxy may know this name
        guarded = port in self._closed_ports()
        for text in addresses:  # one bad address spoils the name: it may be tried in any order
            address = plain_ip(text)
            if address in METADATA or (guarded and is_this_machine(address)):
                raise Blocked
        return await self._through(way_out, host, port) if way_out else await self._first(addresses, port)

    @staticmethod
    async def _look_up(host: str, port: int, limit: float | None) -> list[str]:
        found = await asyncio.wait_for(asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM), limit)
        return list(dict.fromkeys(entry[4][0] for entry in found))

    async def _way_out(self, host: str, port: int) -> str:
        """The proxy for this place, or empty for straight ahead. Only port 80 is taken for plain http."""
        name = f"[{host}]" if ":" in host else host
        try:
            return await asyncio.to_thread(self._proxy, f"{'http' if port == 80 else 'https'}://{name}:{port}") or ""
        except Exception as error:
            raise ProxyFailed("ERR_PROXY_CONNECTION_FAILED") from error  # never quietly straight ahead

    async def _through(self, proxy: str, host: str, port: int) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        """Ask the proxy for a tunnel (HTTP CONNECT)."""
        writer, failed = None, "ERR_PROXY_CONNECTION_FAILED"
        try:
            about = urlsplit(proxy)
            if about.scheme != "http" or not about.hostname:
                raise ValueError("not an http proxy")
            at = about.port or 80
            reader, writer = await self._first(await self._look_up(about.hostname, at, None), at)
            place = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
            lines = [f"CONNECT {place} HTTP/1.1", f"Host: {place}"]
            if about.username is not None:
                secret = f"{unquote(about.username)}:{unquote(about.password or '')}".encode()
                lines.append(f"Proxy-Authorization: Basic {base64.b64encode(secret).decode()}")
            writer.write("\r\n".join([*lines, "", ""]).encode("ascii"))
            answer = (await reader.readuntil(b"\r\n\r\n")).split(None, 2)
            if len(answer) < 2 or not (answer[0].startswith(b"HTTP/") and answer[1][:1] == b"2"):
                failed = "ERR_TUNNEL_CONNECTION_FAILED"
                raise ValueError("refused")
            return reader, writer
        except BaseException as error:
            if writer:
                writer.close()
            if isinstance(error, (OSError, ValueError, EOFError, asyncio.LimitOverrunError)):
                raise ProxyFailed(failed) from error
            raise  # out of time, or closing

    @staticmethod
    async def _first(addresses: list[str], port: int) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        """Try in the system's order, starting the next one when the previous is slow."""
        waiting, tries, error = list(addresses), set(), OSError("no address")
        try:
            while waiting or tries:
                if waiting:
                    tries.add(asyncio.create_task(asyncio.open_connection(waiting.pop(0), port)))
                done, tries = await asyncio.wait(tries, timeout=STAGGER_SECONDS if waiting else None,
                                                 return_when=asyncio.FIRST_COMPLETED)
                winner = None
                for task in done:
                    if task.exception():
                        error = task.exception()
                    elif winner:
                        task.result()[1].close()
                    else:
                        winner = task.result()
                if winner:
                    return winner
            raise error
        finally:
            for task in tries:
                task.cancel()

    @staticmethod
    async def _join(near: asyncio.StreamReader, near_out: asyncio.StreamWriter, far: asyncio.StreamReader, far_out: asyncio.StreamWriter) -> None:
        async def pour(source: asyncio.StreamReader, target: asyncio.StreamWriter) -> None:
            while data := await source.read(CHUNK):
                target.write(data)
                await target.drain()
            if target.can_write_eof():
                target.write_eof()

        both = [asyncio.create_task(pour(near, far_out)), asyncio.create_task(pour(far, near_out))]
        try:
            await asyncio.gather(*both)
        finally:
            for task in both:
                task.cancel()


def _explain(error: BaseException) -> tuple[int, str]:
    """SOCKS answer byte and the browser-style error name."""
    if isinstance(error, Blocked):
        return 2, "ERR_BLOCKED_BY_ADMINISTRATOR"
    if isinstance(error, ProxyFailed):
        return 1, str(error)
    if isinstance(error, (socket.gaierror, UnicodeError)):
        return 4, "ERR_NAME_NOT_RESOLVED"
    if isinstance(error, asyncio.TimeoutError):
        return 6, "ERR_CONNECTION_TIMED_OUT"
    if isinstance(error, ConnectionRefusedError):
        return 5, "ERR_CONNECTION_REFUSED"
    return 1, "ERR_CONNECTION_FAILED"
