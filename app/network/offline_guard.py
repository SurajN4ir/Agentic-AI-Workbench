"""
Legacy urllib-only egress helper; application startup does not install it.

When explicitly installed, it wraps urllib requests only. It does not intercept
HTTPX, raw sockets, subprocesses, native extensions, or host network traffic.
It is not an application-wide or host-level network isolation control.
"""

import logging
import socket
import urllib.request
from ipaddress import ip_address, ip_network
from typing import Any

logger = logging.getLogger("sovereign.network")

# Networks that are always allowed (loopback, link-local)
_ALLOWED_NETWORKS = [
    ip_network("127.0.0.0/8"),
    ip_network("::1/128"),
    ip_network("169.254.0.0/16"),
]


def _is_allowed_host(host: str) -> bool:
    """Return True if the host resolves to a loopback or allowed address."""
    if host in ("localhost", "127.0.0.1", "::1"):
        return True
    try:
        addr = ip_address(host)
        return any(addr in net for net in _ALLOWED_NETWORKS)
    except ValueError:
        # hostname — attempt resolution
        try:
            infos = socket.getaddrinfo(host, None)
            for info in infos:
                addr = ip_address(info[4][0])
                if any(addr in net for net in _ALLOWED_NETWORKS):
                    return True
        except socket.gaierror:
            pass
    return False


class _BlockingHandler(urllib.request.BaseHandler):
    """urllib handler that blocks external connections in strict-offline mode."""

    def http_open(self, req: Any) -> Any:
        self._check(req)
        return urllib.request.HTTPHandler().http_open(req)

    def https_open(self, req: Any) -> Any:
        self._check(req)
        return urllib.request.HTTPSHandler().https_open(req)

    def _check(self, req: Any) -> None:
        host = req.host.split(":")[0]
        if not _is_allowed_host(host):
            logger.error("STRICT_OFFLINE violation: blocked outbound request to %s", req.full_url)
            raise OfflineViolationError(
                f"Strict offline mode is active. External connection to '{req.full_url}' is blocked."
            )


class OfflineViolationError(RuntimeError):
    """Raised when strict-offline mode blocks an outbound network request."""

    pass


_guard_installed = False


def install_offline_guard() -> None:
    """
    Install the urllib-only helper for the current Python process.

    This does not provide application-wide or host-level network isolation.
    """
    global _guard_installed
    if _guard_installed:
        return
    opener = urllib.request.build_opener(_BlockingHandler())
    urllib.request.install_opener(opener)
    _guard_installed = True
    logger.warning(
        "urllib-only egress helper installed; HTTPX, sockets, subprocesses, and "
        "native extensions are not covered. Use independently verified OS controls."
    )
