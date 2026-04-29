"""
Indexing Worker for KAG Knowledge Base.

Consumes indexing jobs from RabbitMQ and processes them:
1. Receives job message from queue
2. Downloads original file from MinIO (if available)
3. Calls IndexingService to process the job
4. Updates job status in Redis
5. Handles retries and dead-letter queue

Uses the same RabbitMQ pattern as app/estimation/messaging/rabbitmq.py
"""

import json
import logging
import traceback
from datetime import datetime, timezone
from typing import Any

import aio_pika
import structlog

from app.knowledge.config import get_settings
from app.knowledge.services.indexing_service import IndexingService

log = structlog.get_logger(__name__)


class IndexingWorker:
    """
    Worker that consumes indexing jobs from RabbitMQ.

    Flow:
    - Connect to RabbitMQ
    - Consume messages from kag.index.queue
    - Process each job (index document chunks into KAG)
    - Acknowledge on success, reject/nack on failure
    - Handle retries with exponential backoff
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        self._connection: aio_pika.abc.AbstractRobustConnection | None = None
        self._channel: aio_pika.abc.AbstractChannel | None = None
        self._queue: aio_pika.abc.AbstractQueue | None = None
        self._retry_exchange: aio_pika.abc.AbstractExchange | None = None
        self._dlq_exchange: aio_pika.abc.AbstractExchange | None = None
        self._indexing_service: IndexingService | None = None
        self._running = False

    async def connect(self) -> None:
        """Connect to RabbitMQ and set up consumer."""
        self._connection = await aio_pika.connect_robust(self.settings.RABBITMQ_URL)
        self._channel = await self._connection.channel()
        await self._channel.set_qos(prefetch_count=10)

        # Declare MAIN exchange first
        self._exchange = await self._channel.declare_exchange(
            self.settings.RABBITMQ_INDEX_EXCHANGE,
            aio_pika.ExchangeType.DIRECT,
            durable=True,
        )

        # Declare retry exchange
        self._retry_exchange = await self._channel.declare_exchange(
            self.settings.RABBITMQ_INDEX_RETRY_EXCHANGE,
            aio_pika.ExchangeType.DIRECT,
            durable=True,
        )

        # Declare DLQ exchange
        self._dlq_exchange = await self._channel.declare_exchange(
            self.settings.RABBITMQ_INDEX_DLQ_EXCHANGE,
            aio_pika.ExchangeType.DIRECT,
            durable=True,
        )

        # Main queue
        self._queue = await self._channel.declare_queue(
            self.settings.RABBITMQ_INDEX_QUEUE,
            durable=True,
        )
        await self._queue.bind(
            self._exchange,
            routing_key=self.settings.RABBITMQ_INDEX_ROUTING_KEY,
        )

        # Retry queue (with DLQ to main exchange)
        retry_queue = await self._channel.declare_queue(
            self.settings.RABBITMQ_INDEX_RETRY_QUEUE,
            durable=True,
            arguments={
                "x-dead-letter-exchange": self.settings.RABBITMQ_INDEX_EXCHANGE,
                "x-dead-letter-routing-key": self.settings.RABBITMQ_INDEX_ROUTING_KEY,
            },
        )
        await retry_queue.bind(
            self._retry_exchange,
            routing_key=self.settings.RABBITMQ_INDEX_ROUTING_KEY,
        )

        # DLQ
        dlq_queue = await self._channel.declare_queue(
            self.settings.RABBITMQ_INDEX_DLQ_QUEUE,
            durable=True,
        )
        await dlq_queue.bind(
            self._dlq_exchange,
            routing_key=self.settings.RABBITMQ_INDEX_ROUTING_KEY,
        )

        # Create indexing service
        self._indexing_service = IndexingService()

        log.info("indexing_worker_connected")

    async def start(self) -> None:
        """Start consuming messages."""
        if self._queue is None:
            await self.connect()

        self._running = True
        log.info("indexing_worker_started")

        async with self._queue.iterator() as queue_iter:
            async for message in queue_iter:
                if not self._running:
                    break

                await self._process_message(message)

    async def stop(self) -> None:
        """Stop the worker."""
        self._running = False
        if self._connection:
            await self._connection.close()
        log.info("indexing_worker_stopped")

    async def _process_message(self, message: aio_pika.abc.AbstractIncomingMessage) -> None:
        """Process a single indexing job message."""
        job_id = None
        try:
            # Parse message
            body = message.body
            if body is None:
                log.warning("indexing_worker_empty_message")
                await message.ack()
                return

            payload = json.loads(body.decode("utf-8"))
            job_id = payload.get("job_id", "unknown")
            file_path = payload.get("file_path", "")
            file_hash = payload.get("file_hash", "")
            chunks = payload.get("chunks", [])
            metadata = payload.get("metadata", {})
            attempt = payload.get("attempt", 1)

            log.info(
                "indexing_worker_processing",
                job_id=job_id,
                file=file_path,
                attempt=attempt,
            )

            # Update Redis status to processing
            if self._indexing_service:
                await self._indexing_service._update_job_status(job_id, "processing")

            # Process the indexing job
            if self._indexing_service:
                result = await self._indexing_service.process_indexing_job(
                    job_id=job_id,
                    file_path=file_path,
                    chunks=chunks,
                    metadata=metadata,
                )

                # Update Redis with success
                await self._indexing_service._update_job_status(
                    job_id,
                    "completed",
                    result=result,
                )

            # Acknowledge message
            await message.ack()

            log.info("indexing_worker_completed", job_id=job_id)

        except Exception as e:
            log.error(
                "indexing_worker_failed",
                job_id=job_id or "unknown",
                error=str(e),
                traceback=traceback.format_exc(),
            )

            # Update Redis with failure
            if job_id and self._indexing_service:
                await self._indexing_service._update_job_status(
                    job_id,
                    "failed",
                    error=str(e),
                )

            # Handle retry or send to DLQ
            await self._handle_failure(message, job_id, e)

    async def _handle_failure(
        self,
        message: aio_pika.abc.AbstractIncomingMessage,
        job_id: str | None,
        error: Exception,
    ) -> None:
        """Handle message processing failure with retry logic."""
        try:
            payload = json.loads(message.body.decode("utf-8"))
            attempt = payload.get("attempt", 1)
            max_retries = self.settings.RABBITMQ_INDEX_MAX_RETRIES or 5

            if attempt < max_retries:
                # Retry with exponential backoff
                payload["attempt"] = attempt + 1
                delay_ms = (self.settings.RABBITMQ_INDEX_BASE_RETRY_DELAY_MS or 1000) * (2 ** (attempt - 1))

                retry_message = aio_pika.Message(
                    body=json.dumps(payload).encode("utf-8"),
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                    correlation_id=job_id or "",
                    headers={
                        "job_id": job_id or "",
                        "attempt": attempt + 1,
                        "x-delay": delay_ms,
                    },
                    expiration=str(delay_ms),
                )

                if self._retry_exchange:
                    await self._retry_exchange.publish(
                        retry_message,
                        routing_key=self.settings.RABBITMQ_INDEX_ROUTING_KEY,
                    )

                log.info(
                    "indexing_worker_retrying",
                    job_id=job_id,
                    attempt=attempt + 1,
                    delay_ms=delay_ms,
                )
            else:
                # Max retries exceeded - send to DLQ
                if self._dlq_exchange:
                    dlq_message = aio_pika.Message(
                        body=message.body,
                        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                        correlation_id=job_id or "",
                        headers={
                            "job_id": job_id or "",
                            "final_error": str(error),
                        },
                    )
                    await self._dlq_exchange.publish(
                        dlq_message,
                        routing_key=self.settings.RABBITMQ_INDEX_ROUTING_KEY,
                    )

                log.error(
                    "indexing_worker_max_retries_exceeded",
                    job_id=job_id,
                    error=str(error),
                )

            # Acknowledge original message (we've handled it via retry/DLQ)
            await message.ack()

        except Exception as retry_error:
            log.error(
                "indexing_worker_retry_failed",
                job_id=job_id,
                error=str(retry_error),
            )
            # Reject without requeue to avoid infinite loops
            await message.reject(requeue=False)


# Entry point for running the worker
async def run_worker() -> None:
    """Run the indexing worker."""
    worker = IndexingWorker()
    try:
        await worker.start()
    except KeyboardInterrupt:
        log.info("indexing_worker_interrupted")
    finally:
        await worker.stop()


if __name__ == "__main__":
    import asyncio

    asyncio.run(run_worker())
