"""No-egress guard for the B4 test. Python imports this file at start-up when its folder is on PYTHONPATH, so it also
covers every Python child process.

What it does: every attempt to open a network connection that is not local is recorded as one JSON line in the file
named by LOCUS_EGRESS_LOG, and then refused with an OSError (a program that swallows the error is still recorded).
Local means loopback addresses and Unix sockets. A connection to a configured proxy (HTTP_PROXY, HTTPS_PROXY,
ALL_PROXY) is NOT local even on 127.0.0.1, because the proxy forwards it outward. Name lookups of non-local names are
recorded and refused too.

What it cannot see: network code inside native extensions (ONNX Runtime, the Chroma core) that does not go through
Python's socket module, and a program that is not Python. The B4 test pairs it with a network namespace for that.
"""

import ipaddress
import json
import os
import socket
import sys
from urllib.parse import urlsplit

_LOG = os.environ.get("LOCUS_EGRESS_LOG")
_LOOPBACK = ("127.", "::1", "::ffff:127.", "localhost")


def _proxies() -> set[tuple[str, int]]:
    found = set()
    for var in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        raw = os.environ.get(var)
        if raw:
            parts = urlsplit(raw if "//" in raw else "//" + raw)
            if parts.hostname and parts.port:
                found.add((parts.hostname, parts.port))
    return found


_PROXIES = _proxies()


def _is_local(host: object, port: object) -> bool:
    if host in (None, "", b""):
        return True
    text = host.decode() if isinstance(host, bytes) else str(host)
    try:
        number = int(port)
    except (TypeError, ValueError):
        number = None
    if (text, number) in _PROXIES:
        return False
    return text.startswith(_LOOPBACK)


def _record(kind: str, target: str) -> None:
    line = json.dumps(
        {"kind": kind, "target": target, "pid": os.getpid(), "argv0": os.path.basename(sys.argv[0] or "")}
    )
    if _LOG:
        with open(_LOG, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")


def _refuse(kind: str, address: object) -> None:
    host, port = (address[0], address[1]) if isinstance(address, tuple) and len(address) >= 2 else (address, None)
    if _is_local(host, port):
        return
    _record(kind, f"{host}:{port}")
    raise OSError(101, f"egress guard: {kind} to {host}:{port} refused")


_connect, _connect_ex, _sendto, _getaddrinfo = (
    socket.socket.connect,
    socket.socket.connect_ex,
    socket.socket.sendto,
    socket.getaddrinfo,
)


def connect(self, address):
    if self.family in (socket.AF_INET, socket.AF_INET6):
        _refuse("connect", address)
    return _connect(self, address)


def connect_ex(self, address):
    if self.family in (socket.AF_INET, socket.AF_INET6):
        try:
            _refuse("connect", address)
        except OSError as exc:
            return exc.errno
    return _connect_ex(self, address)


def sendto(self, data, *args):
    if self.family in (socket.AF_INET, socket.AF_INET6) and args:
        _refuse("sendto", args[-1])
    return _sendto(self, data, *args)


def _is_ip_literal(host: object) -> bool:
    try:
        ipaddress.ip_address(host.decode() if isinstance(host, bytes) else str(host))
    except ValueError:
        return False
    return True


def getaddrinfo(host, port, *args, **kwargs):
    # An IP literal is not a lookup; the connection to it is judged (and recorded) in connect().
    if not _is_ip_literal(host) and not _is_local(host, port):
        _record("dns", str(host))
        raise socket.gaierror(socket.EAI_NONAME, f"egress guard: lookup of {host} refused")
    return _getaddrinfo(host, port, *args, **kwargs)


if _LOG:  # armed only for a test run that names its log file
    socket.socket.connect, socket.socket.connect_ex, socket.socket.sendto = connect, connect_ex, sendto
    socket.getaddrinfo = getaddrinfo
