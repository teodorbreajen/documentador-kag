"""
Indexing Service for KAG Knowledge Base.

Handles the conversion of ingested documents/chunks into KAG-compatible
knowledge units and sends them to KAG server for indexing.

Responsibilities:
- Map chunks to KnowledgeUnit structures
- Extract entities based on file type (Python, YAML, Markdown, etc.)
- Build relations between entities
- Send to KAG via KAGClient
- Update Redis with job status
"""

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

import structlog
from redis.asyncio import Redis

from app.knowledge.clients.kag_client import KAGClient, KAGClientError
from app.knowledge.config import get_settings
from app.knowledge.services.schema_mapper import SchemaMapper

log = structlog.get_logger(__name__)


class IndexingService:
    """
    Service for indexing documents into KAG.

    Flow:
    1. Receive indexing job (from RabbitMQ or direct call)
    2. Map chunks to KAG KnowledgeUnits
    3. Extract entities and relations
    4. Send to KAG server
    5. Update job status in Redis
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        self.kag_client = KAGClient(discover=self.settings.KAG_HTTP_API_DISCOVERY)
        self.schema_mapper = SchemaMapper()
        self._redis: Redis | None = None
        self._key_prefix = self.settings.KAG_JOB_KEY_PREFIX or "kag:job"
        self._ttl_seconds = self.settings.KAG_JOB_TTL_SECONDS or 86400

    async def _get_redis(self) -> Redis:
        """Get or create Redis connection."""
        if self._redis is None:
            redis_url = self.settings.REDIS_URL
            self._redis = Redis.from_url(redis_url, decode_responses=True)
            await self._redis.ping()
        return self._redis

    def _job_key(self, job_id: str) -> str:
        """Build Redis key for a job."""
        return f"{self._key_prefix}:{job_id}"

    async def _load_job(self, job_id: str) -> dict | None:
        """Load job data from Redis."""
        try:
            redis = await self._get_redis()
            raw = await redis.get(self._job_key(job_id))
            if raw is None:
                return None
            return json.loads(raw)
        except Exception as e:
            log.error("redis_load_failed", job_id=job_id, error=str(e))
            return None

    async def _save_job(self, job_id: str, payload: dict) -> None:
        """Save job data to Redis with TTL."""
        try:
            redis = await self._get_redis()
            await redis.set(
                self._job_key(job_id),
                json.dumps(payload),
                ex=self._ttl_seconds,
            )
        except Exception as e:
            log.error("redis_save_failed", job_id=job_id, error=str(e))

    def _utc_now_iso(self) -> str:
        """Get current UTC time as ISO string."""
        return datetime.now(timezone.utc).isoformat()

    async def process_indexing_job(
        self,
        job_id: str | None = None,
        file_path: str | None = None,
        chunks: list[dict[str, Any]] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Process an indexing job.

        Args:
            job_id: Unique job identifier (generated if not provided)
            file_path: Source file path
            chunks: List of chunk dicts with 'text', 'source_path', etc.
            metadata: Additional metadata about the file

        Returns:
            Dict with status, knowledge_units_created, relations_created
        """
        job_id = job_id or str(uuid.uuid4())
        chunks = chunks or []
        metadata = metadata or {}

        log.info(
            "indexing_started",
            job_id=job_id,
            file_path=file_path,
            chunks_count=len(chunks),
        )

        # Update Redis status to "processing"
        await self._update_job_status(job_id, "processing")

        try:
            # Step 1: Map chunks to KnowledgeUnits
            knowledge_units, relations = await self.schema_mapper.map_to_kag(
                file_path=file_path,
                chunks=chunks,
                metadata=metadata,
            )

            log.info(
                "indexing_mapped",
                job_id=job_id,
                knowledge_units=len(knowledge_units),
                relations=len(relations),
            )

            # Step 2: Send to KAG for indexing
            result = await self.kag_client.index_document(
                knowledge_base=self.settings.KAG_KNOWLEDGE_BASE_NAME,
                knowledge_units=knowledge_units,
                chunks=chunks,
                relations=relations,
            )

            # Step 3: Update Redis with success
            await self._update_job_status(
                job_id,
                "indexed",
                result=result,
            )

            log.info("indexing_completed", job_id=job_id)

            return {
                "job_id": job_id,
                "status": "indexed",
                "knowledge_units_created": len(knowledge_units),
                "relations_created": len(relations),
                "kag_response": result,
            }

        except KAGClientError as e:
            log.error("indexing_kag_failed", job_id=job_id, error=str(e))
            await self._update_job_status(
                job_id,
                "failed",
                error=str(e),
            )
            raise

        except Exception as e:
            log.error("indexing_failed", job_id=job_id, error=str(e))
            await self._update_job_status(
                job_id,
                "failed",
                error=str(e),
            )
            raise

    async def _update_job_status(
        self,
        job_id: str,
        status: str,
        result: dict | None = None,
        error: str | None = None,
    ) -> None:
        """
        Update job status in Redis.

        Key: kag:job:{job_id}
        Value: JSON with status, timestamps, result/error
        """
        now = self._utc_now_iso()

        # Load existing job or create new one
        job = await self._load_job(job_id)
        if job is None:
            # New job - create with initial data
            job = {
                "job_id": job_id,
                "status": status,
                "created_at": now,
                "updated_at": now,
                "result": None,
                "error": None,
            }
        else:
            # Update existing job
            job["status"] = status
            job["updated_at"] = now

        # Update result or error if provided
        if result is not None:
            job["result"] = result
        if error is not None:
            job["error"] = error

        # Save to Redis
        await self._save_job(job_id, job)

        log.info(
            "indexing_redis_updated",
            job_id=job_id,
            status=status,
        )

    async def index_single_chunk(
        self,
        chunk: dict[str, Any],
        knowledge_base: str | None = None,
    ) -> dict[str, Any]:
        """
        Index a single chunk (for real-time indexing).

        Args:
            chunk: Chunk dict
            knowledge_base: KB name (defaults to config)

        Returns:
            KAG indexing response
        """
        kb_name = knowledge_base or self.settings.KAG_KNOWLEDGE_BASE_NAME

        knowledge_units, relations = await self.schema_mapper.map_chunk_to_kag(chunk)

        result = await self.kag_client.index_document(
            knowledge_base=kb_name,
            knowledge_units=knowledge_units,
            chunks=[chunk],
            relations=relations,
        )

        log.info(
            "indexing_single_chunk_completed",
            chunk_hash=chunk.get("hash", "unknown")[:8],
        )

        return result


# Factory function
def get_indexing_service() -> IndexingService:
    """Get an IndexingService instance."""
    return IndexingService()
