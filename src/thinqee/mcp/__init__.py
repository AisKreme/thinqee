# SPDX-License-Identifier: Apache-2.0
"""MCP server — the persona as agent infrastructure (Slice 08).

A thin adapter over the existing pipeline: two tools (`ask`, `perspective`), two transports (local
stdio for forks, remote HTTP mounted on the FastAPI service). No pipeline logic lives here — if a
capability is missing, it is built in the core, never in the adapter (ADR-009). Requires the
``[mcp]`` extra.
"""

from thinqee.mcp.server import build_mcp_server

__all__ = ["build_mcp_server"]
