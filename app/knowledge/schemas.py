"""
Pydantic schemas for KAG Knowledge module.

Defines request/response models for all KAG endpoints.
"""

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class QueryMode(str, Enum):
    """Query mode for KAG retrieval."""

    REASONING = "reasoning"
    SIMPLE = "simple"


class DocMode(str, Enum):
    """Documentation generation mode."""

    README = "readme"
    API = "api"
    ARCHITECTURE = "architecture"
    TECHNICAL = "technical"


class JobStatus(str, Enum):
    """Status of an indexing job."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRYING = "retrying"


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------


class KAGHealthResponse(BaseModel):
    """Health check response for KAG service."""

    status: str = Field(..., description="Health status: 'healthy' or 'unhealthy'")
    kag_available: bool = Field(..., description="Whether KAG server is reachable")
    kag_version: str | None = Field(None, description="KAG server version")
    details: dict[str, Any] = Field(default_factory=dict, description="Additional details")


# ---------------------------------------------------------------------------
# Ingestion
# ---------------------------------------------------------------------------


class IngestRequest(BaseModel):
    """Request to ingest documents into KAG."""

    source_root: str = Field(
        default=".",
        description="Root directory to scan for documents",
    )
    force_reindex: bool = Field(
        default=False,
        description="Whether to re-index unchanged files",
    )
    file_extensions: list[str] | None = Field(
        None,
        description="Override allowed extensions (e.g., ['.py', '.md'])",
    )
    excluded_dirs: list[str] | None = Field(
        None,
        description="Override excluded directories",
    )


class IngestResponse(BaseModel):
    """Response after triggering ingestion."""

    job_id: str = Field(..., description="Job ID to track ingestion progress")
    status: JobStatus = Field(..., description="Initial job status")
    files_discovered: int = Field(0, description="Number of files discovered")
    files_queued: int = Field(0, description="Number of files queued for indexing")
    message: str = Field("", description="Human-readable message")


# ---------------------------------------------------------------------------
# Reindex
# ---------------------------------------------------------------------------


class ReindexRequest(BaseModel):
    """Request to force re-indexing of documents."""

    source_root: str = Field(default=".", description="Root directory to re-index")
    clear_existing: bool = Field(
        default=False,
        description="Whether to clear existing index before re-indexing",
    )


class ReindexResponse(BaseModel):
    """Response after triggering re-indexing."""

    job_id: str = Field(..., description="Job ID to track progress")
    status: JobStatus = Field(..., description="Job status")
    message: str = Field("", description="Human-readable message")


# ---------------------------------------------------------------------------
# Query
# ---------------------------------------------------------------------------


class QueryRequest(BaseModel):
    """Request to query the KAG knowledge base."""

    query: str = Field(..., description="Natural language query")
    mode: QueryMode = Field(
        default=QueryMode.REASONING,
        description="Query mode: 'reasoning' or 'simple'",
    )
    max_hops: int = Field(
        default=3,
        ge=1,
        le=10,
        description="Maximum hops for multi-hop reasoning",
    )
    return_sources: bool = Field(
        default=True,
        description="Whether to return source references",
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=50,
        description="Number of top results to return",
    )


class SourceReference(BaseModel):
    """Reference to a source document."""

    source_id: str = Field(..., description="Unique source identifier")
    file_path: str = Field(..., description="Original file path")
    chunk_index: int = Field(..., description="Chunk index within file")
    excerpt: str = Field("", description="Text excerpt from the source")
    score: float = Field(0.0, description="Relevance score")
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata (SHA256, size, etc.)",
    )


class QueryResponse(BaseModel):
    """Response from a KAG query."""

    query: str = Field(..., description="Original query")
    answer: str = Field("", description="Generated answer from KAG")
    sources: list[SourceReference] = Field(
        default_factory=list,
        description="Source references used",
    )
    reasoning_trace: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Reasoning steps (if mode='reasoning')",
    )
    execution_time_ms: float = Field(
        0.0,
        description="Execution time in milliseconds",
    )


# ---------------------------------------------------------------------------
# Documentation Generation
# ---------------------------------------------------------------------------


class GenerateDocRequest(BaseModel):
    """Request to generate documentation."""

    mode: DocMode = Field(
        default=DocMode.README,
        description="Type of documentation to generate",
    )
    source_filter: str | None = Field(
        None,
        description="Optional filter for sources (e.g., 'app/gateway')",
    )
    output_format: str = Field(
        default="markdown",
        description="Output format: 'markdown', 'json', or 'yaml'",
    )
    include_examples: bool = Field(
        default=True,
        description="Whether to include code examples",
    )


class GenerateDocResponse(BaseModel):
    """Response with generated documentation."""

    mode: DocMode = Field(..., description="Documentation mode used")
    content: str = Field("", description="Generated documentation content")
    sources_used: list[str] = Field(
        default_factory=list,
        description="List of source paths used",
    )
    generation_time_ms: float = Field(
        0.0,
        description="Generation time in milliseconds",
    )


# ---------------------------------------------------------------------------
# Job Status
# ---------------------------------------------------------------------------


class JobStatusResponse(BaseModel):
    """Status of an indexing or generation job."""

    job_id: str = Field(..., description="Job identifier")
    status: JobStatus = Field(..., description="Current job status")
    progress: float = Field(
        0.0,
        ge=0.0,
        le=100.0,
        description="Progress percentage (0-100)",
    )
    files_processed: int = Field(0, description="Number of files processed")
    files_total: int = Field(0, description="Total files to process")
    error_message: str | None = Field(None, description="Error message if failed")
    started_at: str | None = Field(None, description="ISO timestamp when started")
    updated_at: str | None = Field(None, description="ISO timestamp of last update")


# ---------------------------------------------------------------------------
# Source Reference (for GET /sources/{source_id})
# ---------------------------------------------------------------------------


class SourceDetailResponse(BaseModel):
    """Detailed information about a source document."""

    source_id: str = Field(..., description="Unique source identifier")
    file_path: str = Field(..., description="Original file path")
    file_size: int = Field(0, description="File size in bytes")
    sha256: str = Field("", description="SHA256 hash of file")
    chunks_count: int = Field(0, description="Number of chunks indexed")
    indexed_at: str | None = Field(None, description="ISO timestamp when indexed")
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata",
    )
