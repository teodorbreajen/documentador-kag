import re
import time
import uuid

import structlog
from fastapi import FastAPI, Request
from prometheus_client import Counter, Gauge, Histogram, make_asgi_app
from starlette.responses import Response

# Sanitizar path para metricas - solo caracteres seguros
_METRIC_PATH_PATTERN = re.compile(r"[^a-zA-Z0-9\-_./]")


def _sanitize_path(path: str) -> str:
    """Sanitiza el path para usar como label en Prometheus."""
    # Truncar paths muy largos
    if len(path) > 200:
        path = path[:200]
    # Reemplazar caracteres no seguros
    return _METRIC_PATH_PATTERN.sub("_", path)


_REQUEST_COUNTER = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["service", "method", "path", "status"],
)

_REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["service", "method", "path"],
)


# ---------------------------------------------------------------------------
# KAG-specific Metrics
# ---------------------------------------------------------------------------

# KAG service health (0=down, 1=up)
KAG_HEALTH_STATUS = Gauge(
    "kag_health_status",
    "KAG service health (0=down, 1=up)",
)

# Ingestion jobs
KAG_INGESTION_JOBS_TOTAL = Counter(
    "kag_ingestion_jobs_total",
    "Total ingestion jobs",
    ["status"],  # "success", "failed", "queued"
)

# Indexed documents
KAG_INDEKED_DOCUMENTS_TOTAL = Counter(
    "kag_indexed_documents_total",
    "Total indexed documents",
)

# Failed documents
KAG_FAILED_DOCUMENTS_TOTAL = Counter(
    "kag_failed_documents_total",
    "Total failed documents",
)

# Query metrics
KAG_QUERY_TOTAL = Counter(
    "kag_query_total",
    "Total KAG queries",
    ["mode"],  # "reasoning", "simple", etc.
)

KAG_QUERY_LATENCY = Histogram(
    "kag_query_latency_seconds",
    "KAG query latency",
)

# Retrieval sources
KAG_RETRIEVAL_SOURCES = Histogram(
    "kag_retrieval_sources_total",
    "Sources retrieved per query",
)

# Fallback to LLM
KAG_FALLBACK_TOTAL = Counter(
    "kag_fallback_total",
    "Total fallbacks to LLM",
)


def _extract_or_create_ids(request: Request) -> tuple[str, str]:
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    correlation_id = request.headers.get("x-correlation-id") or request_id
    return request_id, correlation_id


def attach_observability(app: FastAPI, service_name: str) -> None:
    """Attach middleware for request IDs, correlation IDs, and service metrics."""

    @app.middleware("http")
    async def observability_middleware(request: Request, call_next):
        request_id, correlation_id = _extract_or_create_ids(request)
        request.state.request_id = request_id
        request.state.correlation_id = correlation_id

        structlog.contextvars.bind_contextvars(
            request_id=request_id,
            correlation_id=correlation_id,
            service=service_name,
        )

        start = time.perf_counter()
        response = Response(status_code=500)
        # Sanitizar path para prevenir injection en metricas
        raw_path = request.url.path
        safe_path = _sanitize_path(raw_path)
        try:
            response = await call_next(request)
            return response
        finally:
            duration = time.perf_counter() - start
            status_code = str(response.status_code)
            _REQUEST_COUNTER.labels(service_name, request.method, safe_path, status_code).inc()
            _REQUEST_LATENCY.labels(service_name, request.method, safe_path).observe(duration)

            response.headers["x-request-id"] = request_id
            response.headers["x-correlation-id"] = correlation_id
            structlog.contextvars.clear_contextvars()

    app.mount("/metrics", make_asgi_app())
