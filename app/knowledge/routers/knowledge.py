"""
Knowledge Router - KAG Endpoints.

Exposes KAG functionality via FastAPI endpoints:
- GET /api/v1/kag/health
- POST /api/v1/kag/ingest
- POST /api/v1/kag/reindex
- POST /api/v1/kag/query
- POST /api/v1/kag/generate-doc
- GET /api/v1/kag/jobs/{job_id}
- GET /api/v1/kag/sources/{source_id}
"""

import logging
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from fastapi.security import APIKeyHeader

from app.knowledge.clients.kag_client import KAGClientError, get_kag_client
from app.knowledge.config import get_settings
from app.knowledge.services.documentation_service import get_documentation_service
from app.knowledge.services.ingestion_service import get_ingestion_service
from app.knowledge.services.retrieval_service import get_retrieval_service
from app.shared.security import get_security_headers, mask_sensitive_data

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/v1/kag", tags=["KAG Knowledge"])

# API Key header for internal auth (optional, depending on config)
INTERNAL_KAG_HEADER = APIKeyHeader(name="x-kag-api-key", auto_error=False)


# ---------------------------------------------------------------------------
# Dependencies
# ---------------------------------------------------------------------------


async def get_kag_health() -> dict:
    """Check KAG health."""
    client = get_kag_client(discover=True)
    try:
        return await client.health_check()
    except KAGClientError as e:
        raise HTTPException(status_code=503, detail=f"KAG unavailable: {e.message}") from e


async def verify_kag_auth(
    x_kag_api_key: Annotated[str | None, Depends(INTERNAL_KAG_HEADER)] = None,
) -> str | None:
    """
    Verify authentication for KAG write operations.

    Returns:
        API key if valid, None if auth disabled
    """
    settings = get_settings()

    # Auth not required for read operations in development
    if not settings.KAG_ENABLED:
        return None

    # TODO: Implement proper auth check if KAG_AUTH_ENABLED is True
    # For now, just check if key is provided for write operations
    return x_kag_api_key


# ---------------------------------------------------------------------------
# Schemas (Pydantic models for requests/responses)
# ---------------------------------------------------------------------------


class KAGHealthResponse(BaseModel):
    """Health check response."""

    status: str
    service: str = "kag"
    version: str | None = None
    details: dict | None = None


class IngestRequest(BaseModel):
    """Request to ingest documents."""

    source_root: str | None = None
    force_reindex: bool = False
    files: list[str] | None = None  # Optional list of specific files


class IngestResponse(BaseModel):
    """Response from ingestion."""

    job_id: str | None = None
    status: str
    files_processed: int = 0
    chunks_created: int = 0
    failed_files: list[str] = []
    message: str | None = None


class ReindexRequest(BaseModel):
    """Request to reindex all documents."""

    force: bool = True
    source_root: str | None = None


class QueryRequest(BaseModel):
    """Query request to KAG."""

    query: str
    mode: str = "reasoning"
    max_hops: int = 3
    return_sources: bool = True


class QueryResponse(BaseModel):
    """Query response from KAG."""

    answer: str
    sources: list[dict] = []
    entities: list[dict] = []
    relations: list[dict] = []
    query: str | None = None


class GenerateDocRequest(BaseModel):
    """Request to generate documentation."""

    mode: str = "readme"  # readme, architecture, api, security, etc.
    output_format: str = "markdown"  # markdown, latex
    extra_context: dict | None = None


class GenerateDocResponse(BaseModel):
    """Response with generated documentation."""

    content: str
    sources: list[dict] = []
    mode: str
    output_format: str
    warnings: list[str] = []
    tokens_used: dict | None = None


class SourceReference(BaseModel):
    """Source reference."""

    source_path: str
    start_line: int | None = None
    end_line: int | None = None
    section_title: str | None = None
    chunk_id: str | None = None
    entity_id: str | None = None
    text_snippet: str | None = None
    relevance: float | None = None


class JobStatusResponse(BaseModel):
    """Job status response."""

    job_id: str
    status: str  # pending, processing, indexed, failed
    created_at: str | None = None
    updated_at: str | None = None
    result: dict | None = None
    error: str | None = None


# ---------------------------------------------------------------------------
# Health Check
# ---------------------------------------------------------------------------


@router.get("/health", response_model=KAGHealthResponse)
async def health_check() -> dict:
    """
    Check KAG/OpenSPG service health.

    Returns:
        Health status of KAG service
    """
    settings = get_settings()

    if not settings.KAG_ENABLED:
        return {
            "status": "disabled",
            "service": "kag",
            "message": "KAG is disabled in configuration",
        }

    try:
        client = get_kag_client(discover=True)
        result = await client.health_check()

        log.info("kag_health_check_success", response=result)

        return {
            "status": result.get("status", "unknown"),
            "service": "kag",
            "version": result.get("version"),
            "details": result,
        }
    except KAGClientError as e:
        log.error("kag_health_check_failed", error=str(e))
        return {
            "status": "unhealthy",
            "service": "kag",
            "error": str(e),
        }
    except Exception as e:
        log.error("kag_health_check_error", error=str(e))
        return {
            "status": "error",
            "service": "kag",
            "error": str(e),
        }


# ---------------------------------------------------------------------------
# Ingestion
# ---------------------------------------------------------------------------


@router.post("/ingest", response_model=IngestResponse, status_code=202)
async def ingest_documents(
    request: IngestRequest,
    _auth: str | None = Depends(verify_kag_auth),
) -> dict:
    """
    Ingest documents into KAG knowledge base.

    Starts an asynchronous ingestion job.
    """
    settings = get_settings()

    if not settings.KAG_ENABLED:
        raise HTTPException(status_code=503, detail="KAG is disabled")

    if not settings.DOC_INGESTION_ENABLED:
        raise HTTPException(status_code=503, detail="Document ingestion is disabled")

    log.info(
        "kag_ingestion_requested",
        source_root=request.get("source_root"),
        force_reindex=request.get("force_reindex"),
    )

    try:
        ingestion_service = get_ingestion_service()

        result = await ingestion_service.ingest_from_source_root(
            source_root=request.get("source_root"),
            force_reindex=request.get("force_reindex", False),
        )

        log.info("kag_ingestion_queued", **result)

        return {
            "job_id": None,  # TODO: Return actual job_id from RabbitMQ
            "status": result.get("status", "queued"),
            "files_processed": result.get("files_processed", 0),
            "chunks_created": result.get("chunks_created", 0),
            "failed_files": result.get("failed_files", []),
            "message": "Ingestion job queued",
        }

    except Exception as e:
        log.error("kag_ingestion_failed", error=str(e))
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.post("/reindex", status_code=202)
async def reindex_all(
    request: ReindexRequest,
    _auth: str | None = Depends(verify_kag_auth),
) -> dict:
    """
    Force reindexing of all documents.

    Ignores previous hashes and re-ingests everything.
    """
    settings = get_settings()

    if not settings.KAG_ENABLED:
        raise HTTPException(status_code=503, detail="KAG is disabled")

    log.info("kag_reindex_requested", force=request.get("force"))

    # Similar to ingest but with force_reindex=True
    ingestion_service = get_ingestion_service()

    result = await ingestion_service.ingest_from_source_root(
        source_root=request.get("source_root"),
        force_reindex=request.get("force", True),
    )

    return {
        "status": "reindexing",
        "files_processed": result.get("files_processed", 0),
        "message": "Reindexing job queued",
    }


# ---------------------------------------------------------------------------
# Query
# ---------------------------------------------------------------------------


@router.post("/query", response_model=QueryResponse)
async def query_knowledge(
    request: QueryRequest,
) -> dict:
    """
    Query the KAG knowledge base.

    Returns answer with source references.
    """
    settings = get_settings()

    if not settings.KAG_ENABLED:
        raise HTTPException(status_code=503, detail="KAG is disabled")

    if not request.get("query"):
        raise HTTPException(status_code=400, detail="Query is required")

    log.info(
        "kag_query_requested",
        query=request["query"][:100],
        mode=request.get("mode", "reasoning"),
    )

    try:
        retrieval_service = get_retrieval_service()

        result = await retrieval_service.retrieve(
            query=request["query"],
            mode=request.get("mode", "reasoning"),
            max_hops=request.get("max_hops", 3),
            return_sources=request.get("return_sources", True),
        )

        return {
            "answer": result.get("answer", ""),
            "sources": result.get("sources", []),
            "entities": result.get("entities", []),
            "relations": result.get("relations", []),
            "query": request["query"],
        }

    except KAGClientError as e:
        log.error("kag_query_failed", error=str(e))
        raise HTTPException(status_code=502, detail=f"KAG query failed: {e.message}") from e
    except Exception as e:
        log.error("kag_query_error", error=str(e))
        raise HTTPException(status_code=500, detail=str(e)) from e


# ---------------------------------------------------------------------------
# Generate Documentation
# ---------------------------------------------------------------------------


@router.post("/generate-doc", response_model=GenerateDocResponse)
async def generate_documentation(
    request: GenerateDocRequest,
) -> dict:
    """
    Generate technical documentation from KAG knowledge base.

    Modes: readme, architecture, api, security, installation, usage, decisions, full_report
    """
    settings = get_settings()

    if not settings.KAG_ENABLED:
        raise HTTPException(status_code=503, detail="KAG is disabled")

    mode = request.get("mode", "readme")
    valid_modes = [
        "readme",
        "architecture",
        "api",
        "security",
        "installation",
        "usage",
        "decisions",
        "full_report",
    ]

    if mode not in valid_modes:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid mode: {mode}. Valid modes: {valid_modes}",
        )

    log.info(
        "kag_generate_doc_requested",
        mode=mode,
        output_format=request.get("output_format", "markdown"),
    )

    try:
        doc_service = get_documentation_service()

        result = await doc_service.generate_documentation(
            mode=mode,
            output_format=request.get("output_format", "markdown"),
            extra_context=request.get("extra_context"),
        )

        return {
            "content": result.get("content", ""),
            "sources": result.get("sources", []),
            "mode": mode,
            "output_format": request.get("output_format", "markdown"),
            "warnings": result.get("warnings", []),
            "tokens_used": result.get("tokens_used"),
        }

    except KAGClientError as e:
        log.error("kag_generate_doc_failed", error=str(e))
        raise HTTPException(status_code=502, detail=f"Documentation generation failed: {e.message}") from e
    except Exception as e:
        log.error("kag_generate_doc_error", error=str(e))
        raise HTTPException(status_code=500, detail=str(e)) from e


# ---------------------------------------------------------------------------
# Job Status
# ---------------------------------------------------------------------------


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(job_id: str) -> dict:
    """
    Get status of an ingestion/indexing job.

    Returns:
        Job status with details
    """
    settings = get_settings()

    if not settings.KAG_ENABLED:
        raise HTTPException(status_code=503, detail="KAG is disabled")

    log.info("kag_job_status_requested", job_id=job_id[:8] + "...")

    # TODO: Implement Redis lookup for job status
    # For now, return placeholder
    return {
        "job_id": job_id,
        "status": "pending",  # or "processing", "indexed", "failed"
        "created_at": None,
        "updated_at": None,
        "result": None,
        "error": None,
        "message": "Job status lookup not yet implemented (Redis integration pending)",
    }


# ---------------------------------------------------------------------------
# Source Retrieval
# ---------------------------------------------------------------------------


@router.get("/sources/{source_id}", response_model=SourceReference)
async def get_source_reference(source_id: str) -> dict:
    """
    Get a specific source reference by ID.

    Returns:
        Source reference with metadata
    """
    settings = get_settings()

    if not settings.KAG_ENABLED:
        raise HTTPException(status_code=503, detail="KAG is disabled")

    log.info("kag_source_requested", source_id=source_id[:8] + "...")

    try:
        retrieval_service = get_retrieval_service()

        result = await retrieval_service.get_sources(source_ids=[source_id])

        sources = result.get("sources", [])
        if not sources:
            raise HTTPException(status_code=404, detail=f"Source not found: {source_id}")

        src = sources[0]
        return {
            "source_path": src.get("source_path", "unknown"),
            "start_line": src.get("start_line"),
            "end_line": src.get("end_line"),
            "section_title": src.get("section_title"),
            "chunk_id": src.get("chunk_id"),
            "entity_id": src.get("entity_id"),
            "text_snippet": src.get("text_snippet", "")[:200],
            "relevance": src.get("relevance"),
        }

    except KAGClientError as e:
        log.error("kag_source_failed", error=str(e))
        raise HTTPException(status_code=502, detail=str(e)) from e
    except HTTPException:
        raise
    except Exception as e:
        log.error("kag_source_error", error=str(e))
        raise HTTPException(status_code=500, detail=str(e)) from e


# ---------------------------------------------------------------------------
# Include in main router
# ---------------------------------------------------------------------------

def get_knowledge_router() -> APIRouter:
    """Get the knowledge router for inclusion in main app."""
    return router
