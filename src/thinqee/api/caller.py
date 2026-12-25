# SPDX-License-Identifier: Apache-2.0
"""Whom a request counts against in the rate limit. Held in memory only, never logged or stored."""

from __future__ import annotations

import functools
import ipaddress
import logging

from thinqee.config import env_number

_log = logging.getLogger("thinqee")


@functools.cache  # once is enough
def _point_out_proxy() -> None:
    # "If", because anybody can send this header, and trusting it without a proxy lifts the limits.
    _log.warning("A request came with X-Forwarded-For and THINQEE_TRUST_PROXY is not set. If there is a proxy in "
                 "front of this server, all visitors count as one. Then set it to the number of proxies.")


def trusted_proxies() -> int:
    """``THINQEE_TRUST_PROXY``: how many reverse proxies stand in front of the server (default: none)."""
    return env_number("THINQEE_TRUST_PROXY", "0")


def caller(request) -> str:
    """The address the outermost trusted proxy saw, or that of the connection without a proxy.

    Every proxy appends to ``X-Forwarded-For``, so the visitor is found by counting from the right.
    Whatever a client writes into the header itself ends up further left and is ignored."""
    proxies = trusted_proxies()
    seen = [a.strip() for a in ",".join(request.headers.getlist("x-forwarded-for")).split(",") if a.strip()]
    if 0 < proxies <= len(seen):
        return _customer(seen[-proxies])
    if seen and not proxies:
        _point_out_proxy()
    return _customer(request.client.host) if request.client else "unknown"


def _customer(address: str) -> str:
    """An IPv6 connection comes with a whole /64 to pick addresses from, so that counts as one caller."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if isinstance(ip, ipaddress.IPv4Address):
        return address
    return str(ip.ipv4_mapped or ipaddress.IPv6Network((ip, 64), strict=False))
