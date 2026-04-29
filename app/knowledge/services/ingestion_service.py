"""
Ingestion Service for KAG Knowledge Base.

Handles document ingestion from the project into KAG:
- Walks DOC_SOURCE_ROOT
- Filters by DOC_ALLOWED_EXTENSIONS
- Excludes DOC_EXCLUDED_DIRS
- Calculates SHA256 to avoid re-indexing unchanged files
- Reads content based on file type
- Splits into controlled chunks with source metadata
- Uploads originals to MinIO if configured
- Sends indexing jobs to RabbitMQ
"""

import hashlib
import json
import logging
import os
from pathlib import Path
from typing import Any

import aio_pika
import structlog

from app.knowledge.config import get_settings
from app.knowledge.services.source_resolver import SourceResolver

log = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# RabbitMQ Publisher for Indexing Jobs
# ---------------------------------------------------------------------------


class IndexingJobPublisher:
    """Publishes indexing jobs to RabbitMQ for async processing."""

    def __init__(self, settings) -> None:
        self.settings = settings
        self._connection = None
        self._channel = None
        self._exchange = None

    async def connect(self) -> None:
        """Connect to RabbitMQ and declare exchanges/queues."""
        self._connection = await aio_pika.connect_robust(self.settings.RABBITMQ_URL)
        self._channel = await self._connection.channel()
        await self._channel.set_qos(prefetch_count=10)

        # Main exchange and queue
        self._exchange = await self._channel.declare_exchange(
            self.settings.RABBITMQ_INDEX_EXCHANGE,
            aio_pika.ExchangeType.DIRECT,
            durable=True,
        )

        main_queue = await self._channel.declare_queue(
            self.settings.RABBITMQ_INDEX_QUEUE,
            durable=True,
        )
        await main_queue.bind(
            self._exchange,
            routing_key=self.settings.RABBITMQ_INDEX_ROUTING_KEY,
        )

        # Retry exchange and queue
        retry_exchange = await self._channel.declare_exchange(
            self.settings.RABBITMQ_INDEX_RETRY_EXCHANGE,
            aio_pika.ExchangeType.DIRECT,
            durable=True,
        )

        retry_queue = await self._channel.declare_queue(
            self.settings.RABBITMQ_INDEX_RETRY_QUEUE,
            durable=True,
            arguments={
                "x-dead-letter-exchange": self.settings.RABBITMQ_INDEX_EXCHANGE,
                "x-dead-letter-routing-key": self.settings.RABBITMQ_INDEX_ROUTING_KEY,
            },
        )
        await retry_queue.bind(
            retry_exchange,
            routing_key=self.settings.RABBITMQ_INDEX_ROUTING_KEY,
        )

        # DLQ
        dlq_exchange = await self._channel.declare_exchange(
            self.settings.RABBITMQ_INDEX_DLQ_EXCHANGE,
            aio_pika.ExchangeType.DIRECT,
            durable=True,
        )

        dlq_queue = await self._channel.declare_queue(
            self.settings.RABBITMQ_INDEX_DLQ_QUEUE,
            durable=True,
        )
        await dlq_queue.bind(
            dlq_exchange,
            routing_key=self.settings.RABBITMQ_INDEX_ROUTING_KEY,
        )

    async def close(self) -> None:
        """Close RabbitMQ connection."""
        if self._connection:
            await self._connection.close()

    async def publish(
        self,
        job_id: str,
        file_path: str,
        file_hash: str,
        chunks: list[dict],
        metadata: dict[str, Any],
    ) -> None:
        """Publish an indexing job to RabbitMQ."""
        if not self._exchange:
            raise RuntimeError("Publisher not connected")

        message_body = {
            "job_id": job_id,
            "file_path": file_path,
            "file_hash": file_hash,
            "chunks": chunks,
            "metadata": metadata,
            "attempt": 1,
        }

        body = json.dumps(message_body).encode("utf-8")
        message = aio_pika.Message(
            body=body,
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            correlation_id=job_id,
            headers={
                "job_id": job_id,
                "attempt": 1,
            },
        )

        await self._exchange.publish(
            message,
            routing_key=self.settings.RABBITMQ_INDEX_ROUTING_KEY,
        )
        log.info("indexing_job_published", job_id=job_id, file=file_path)


# Chunking constants
DEFAULT_CHUNK_MAX = 2500
DEFAULT_CHUNK_OVERLAP = 250
DEFAULT_MIN_CHUNK_SIZE = 100


class IngestionService:
    """
    Service for ingesting documents into KAG.

    Responsibilities:
    - Walk source directories
    - Filter files by extension and directory exclusions
    - Calculate hashes to detect changes
    - Read and chunk documents
    - Upload originals to MinIO (optional)
    - Queue indexing jobs to RabbitMQ
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        self.source_resolver = SourceResolver()
        self._allowed_extensions: list[str] | None = None
        self._excluded_dirs: set[str] | None = None
        self._publisher: IndexingJobPublisher | None = None

    def _get_allowed_extensions(self) -> list[str]:
        """Parse and cache allowed extensions."""
        if self._allowed_extensions is None:
            ext_str = self.settings.DOC_ALLOWED_EXTENSIONS
            # Parse ".py,.md" -> [".py", ".md"]
            self._allowed_extensions = [
                ext.strip() for ext in ext_str.split(",") if ext.strip()
            ]
        return self._allowed_extensions

    def _get_excluded_dirs(self) -> set[str]:
        """Parse and cache excluded directories."""
        if self._excluded_dirs is None:
            excluded_str = self.settings.DOC_EXCLUDED_DIRS
            self._excluded_dirs = {
                d.strip() for d in excluded_str.split(",") if d.strip()
            }
        return self._excluded_dirs

    def _should_include_file(self, file_path: Path) -> bool:
        """Check if file should be included based on extension."""
        allowed = self._get_allowed_extensions()
        return file_path.suffix in allowed

    def _should_exclude_dir(self, dir_path: Path) -> bool:
        """Check if directory should be excluded."""
        excluded = self._get_excluded_dirs()
        # Check if any part of the path is in excluded dirs
        for part in dir_path.parts:
            if part in excluded:
                return True
        return False

    def _calculate_sha256(self, file_path: Path) -> str:
        """Calculate SHA256 hash of a file."""
        sha256_hash = hashlib.sha256()
        try:
            with open(file_path, "rb") as f:
                # Read in chunks to handle large files
                for byte_block in iter(lambda: f.read(4096), b""):
                    sha256_hash.update(byte_block)
            return sha256_hash.hexdigest()
        except Exception as e:
            log.error("ingestion_hash_failed", file=str(file_path), error=str(e))
            return ""

    def _read_file_content(self, file_path: Path) -> str | None:
        """
        Read file content based on type.

        Returns:
            File content as string, or None if unreadable.
        """
        suffix = file_path.suffix.lower()

        # Text-based files
        if suffix in [".py", ".md", ".txt", ".yml", ".yaml", ".toml", ".json", ".html", ".css", ".js", ".ts", ".tsx"]:
            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    return f.read()
            except Exception as e:
                log.error("ingestion_read_failed", file=str(file_path), error=str(e))
                return None

        # PDF - placeholder for future implementation
        elif suffix == ".pdf":
            log.warning("ingestion_pdf_not_implemented", file=str(file_path))
            # TODO: Implement PDF extraction using PyPDF2 or similar
            return None

        # DOC/DOCX - placeholder for future implementation
        elif suffix in [".doc", ".docx"]:
            log.warning("ingestion_doc_not_implemented", file=str(file_path))
            # TODO: Implement DOC/DOCX extraction using python-docx
            return None

        else:
            log.warning("ingestion_unknown_type", file=str(file_path), type=suffix)
            return None

    def _split_into_chunks(
        self,
        text: str,
        source_path: str,
        max_chars: int | None = None,
        overlap_chars: int | None = None,
    ) -> list[dict[str, Any]]:
        """
        Split text into controlled chunks with source metadata.

        Returns:
            List of chunk dicts with: text, source_path, start_line, end_line, hash
        """
        max_c = max_chars or self.settings.DOC_CHUNK_MAX_CHARS or DEFAULT_CHUNK_MAX
        overlap = overlap_chars or self.settings.DOC_CHUNK_OVERLAP_CHARS or DEFAULT_CHUNK_OVERLAP
        min_chunk = DEFAULT_MIN_CHUNK_SIZE

        if len(text) <= max_c:
            return [{
                "text": text,
                "source_path": source_path,
                "start_line": 1,
                "end_line": len(text.splitlines()),
                "hash": hashlib.sha256(text.encode()).hexdigest()[:16],
            }]

        chunks = []
        lines = text.splitlines()
        total_lines = len(lines)

        # Estimate chars per line for splitting
        current_chunk = []
        current_chars = 0
        start_line = 1

        for i, line in enumerate(lines, 1):
            line_len = len(line) + 1  # +1 for newline

            if current_chars + line_len > max_c and current_chunk:
                # Create chunk
                chunk_text = "\n".join(current_chunk)
                chunks.append({
                    "text": chunk_text,
                    "source_path": source_path,
                    "start_line": start_line,
                    "end_line": i - 1,
                    "hash": hashlib.sha256(chunk_text.encode()).hexdigest()[:16],
                })

                # Start new chunk with overlap
                overlap_start = max(0, len(current_chunk) - (overlap // max(1, len(chunk_text) // len(current_chunk)) if current_chunk else 0))
                current_chunk = current_chunk[overlap_start:]
                current_chars = sum(len(l) + 1 for l in current_chunk)
                start_line = i - len(current_chunk)

            current_chunk.append(line)
            current_chars += line_len

        # Last chunk
        if current_chunk:
            chunk_text = "\n".join(current_chunk)
            chunks.append({
                "text": chunk_text,
                "source_path": source_path,
                "start_line": start_line,
                "end_line": total_lines,
                "hash": hashlib.sha256(chunk_text.encode()).hexdigest()[:16],
            })

        return chunks

    async def ingest_from_source_root(
        self,
        source_root: str | None = None,
        force_reindex: bool = False,
    ) -> dict[str, Any]:
        """
        Ingest all documents from the configured source root.

        Args:
            source_root: Override DOC_SOURCE_ROOT
            force_reindex: Ignore previous hashes

        Returns:
            Dict with job_id, files_processed, chunks_created, status
        """
        root = Path(source_root or self.settings.DOC_SOURCE_ROOT)
        if not root.exists():
            raise ValueError(f"Source root does not exist: {root}")

        log.info("ingestion_started", root=str(root), force_reindex=force_reindex)

        # TODO: Connect to Redis to check previous hashes
        # For now, we'll process all files

        files_processed = 0
        chunks_created = 0
        failed_files = []
        job_ids = []

        for file_path in root.rglob("*"):
            if not file_path.is_file():
                continue

            # Check exclusions
            if self._should_exclude_dir(file_path.parent):
                continue

            # Check extension
            if not self._should_include_file(file_path):
                continue

            try:
                # Calculate hash
                file_hash = self._calculate_sha256(file_path)
                if not file_hash:
                    continue

                # TODO: Check Redis for previous hash if not force_reindex
                # if not force_reindex and self._hash_exists_in_redis(file_hash):
                #     log.debug("ingestion_skipping_unchanged", file=str(file_path))
                #     continue

                # Read content
                content = self._read_file_content(file_path)
                if content is None:
                    failed_files.append(str(file_path))
                    continue

                # Split into chunks
                chunks = self._split_into_chunks(
                    text=content,
                    source_path=str(file_path),
                )

                # Upload original to MinIO if configured
                if self.settings.DOC_STORE_ORIGINALS_IN_MINIO:
                    await self._upload_to_minio(file_path, content)

                # Queue indexing job to RabbitMQ
                job_id = await self._queue_indexing_job(
                    file_path=str(file_path),
                    file_hash=file_hash,
                    chunks=chunks,
                    metadata={
                        "size": file_path.stat().st_size,
                        "extension": file_path.suffix,
                    },
                )
                job_ids.append(job_id)

                files_processed += 1
                chunks_created += len(chunks)

                log.info(
                    "ingestion_file_processed",
                    file=str(file_path),
                    chunks=len(chunks),
                    hash=file_hash[:8] + "...",
                )

            except Exception as e:
                log.error("ingestion_file_failed", file=str(file_path), error=str(e))
                failed_files.append(str(file_path))

        result = {
            "status": "queued" if files_processed > 0 else "no_files",
            "files_processed": files_processed,
            "chunks_created": chunks_created,
            "failed_files": failed_files,
            "job_ids": job_ids,
        }

        log.info("ingestion_completed", **result)
        return result

    async def _upload_to_minio(self, file_path: Path, content: str) -> None:
        """Upload original file to MinIO."""
        # TODO: Implement MinIO upload using boto3 or minio-py
        log.info("ingestion_minio_upload_placeholder", file=str(file_path))
        pass

    async def _ensure_publisher(self) -> IndexingJobPublisher:
        """Get or create RabbitMQ publisher."""
        if self._publisher is None:
            self._publisher = IndexingJobPublisher(self.settings)
            await self._publisher.connect()
        return self._publisher

    async def _queue_indexing_job(
        self,
        file_path: str,
        file_hash: str,
        chunks: list[dict],
        metadata: dict[str, Any],
    ) -> str:
        """
        Queue an indexing job to RabbitMQ.

        Returns:
            job_id for tracking
        """
        import uuid

        job_id = str(uuid.uuid4())

        publisher = await self._ensure_publisher()

        await publisher.publish(
            job_id=job_id,
            file_path=file_path,
            file_hash=file_hash,
            chunks=chunks,
            metadata=metadata,
        )

        log.info(
            "indexing_queued",
            job_id=job_id,
            file=file_path,
            chunks_count=len(chunks),
        )

        return job_id


# Factory function
def get_ingestion_service() -> IngestionService:
    """Get an IngestionService instance."""
    return IngestionService()
