# SPDX-License-Identifier: Apache-2.0
"""A thin tracing facade — real OpenTelemetry spans when available, no-ops otherwise."""

from __future__ import annotations

import os
from contextlib import contextmanager

_TRACER = None
_TRIED = False


def _tracer():
    global _TRACER, _TRIED
    if not _TRIED:
        _TRIED = True
        try:
            from opentelemetry import trace

            _TRACER = trace.get_tracer("thinqee")
        except ImportError:
            _TRACER = None
    return _TRACER


@contextmanager
def span(name: str, **attributes):
    """Start a span with identity-free attributes. A no-op if OpenTelemetry isn't set up."""
    tracer = _tracer()
    if tracer is None:
        yield None
        return
    with tracer.start_as_current_span(name) as s:
        for key, value in attributes.items():
            if value is not None:
                s.set_attribute(key, value)
        yield s


def setup_tracing(*, service_name: str = "thinqee", endpoint: str | None = None) -> bool:
    """Configure OTLP export to a self-hosted collector (Phoenix). Returns True if enabled.

    Endpoint resolution: explicit arg → ``PHOENIX_COLLECTOR_ENDPOINT`` →
    ``OTEL_EXPORTER_OTLP_ENDPOINT``. With none set, tracing stays a no-op.
    """
    endpoint = endpoint or os.environ.get("PHOENIX_COLLECTOR_ENDPOINT") or os.environ.get(
        "OTEL_EXPORTER_OTLP_ENDPOINT"
    )
    if not endpoint:
        return False
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError:
        return False

    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    trace.set_tracer_provider(provider)
    global _TRACER, _TRIED
    _TRACER, _TRIED = trace.get_tracer("thinqee"), True
    return True
