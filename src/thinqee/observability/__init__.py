# SPDX-License-Identifier: Apache-2.0
"""Observability: OpenTelemetry tracing that exports to a self-hosted collector (Phoenix).

Tracing is optional and safe-by-default: without the ``[observability]`` extra, or without a
configured OTLP endpoint, every span call is a cheap no-op. Data never leaves your infra —
Phoenix is self-hosted (ADR-006). Span attributes are identity-free (question text is allowed;
contact emails are never traced).
"""

from thinqee.observability.tracing import setup_tracing, span

__all__ = ["setup_tracing", "span"]
