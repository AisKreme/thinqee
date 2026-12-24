# SPDX-License-Identifier: Apache-2.0
"""Whom a request counts against in the rate limit. Held in memory only, never logged or stored."""

from __future__ import annotations

import ipaddress
import os


def trusted_proxies() -> int:
    """``THINQEE_TRUST_PROXY``: how many reverse proxies stand in front of the server (default: none)."""
    value = os.environ.get("THINQEE_TRUST_PROXY", "").strip()
    return int(value) if value.isdigit() else 0


def caller(request) -> str:
    """The address the outermost trusted proxy saw, or that of the connection without a proxy.

    Every proxy appends to ``X-Forwarded-For``, so the visitor is found by counting from the right.
    Whatever a client writes into the header itself ends up further left and is ignored."""
    proxies = trusted_proxies()
    seen = [a.strip() for a in ",".join(request.headers.getlist("x-forwarded-for")).split(",") if a.strip()]
    if 0 < proxies <= len(seen):
        return _customer(seen[-proxies])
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
