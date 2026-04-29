"""
Retrieval Service for KAG Knowledge Base.

Handles querying the KAG knowledge base and retrieving
structured responses with sources.

Responsibilities:
- Query KAG via KAGClient
- Retrieve entities, relations, chunks, and sources
- Return structured response with full source attribution
"""

import logging
from typing import Any

import structlog

from app.knowledge.clients.kag_client import KAGClient, KAGClientError
from app.knowledge.config import get_settings

log = structlog.get_logger(__name__)


class RetrievalService:
    """
    Service for retrieving information from KAG.

    Usage:
        service = RetrievalService()
        result = await service.retrieve("What endpoints does the gateway expose?")
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        self.kag_client = KAGClient(discover=self.settings.KAG_HTTP_API_DISCOVERY)

    async def retrieve(
        self,
        query: str,
        mode: str = "reasoning",
        max_hops: int = 3,
        return_sources: bool = True,
    ) -> dict[str, Any]:
        """
        Retrieve information from KAG knowledge base.

        Args:
            query: Natural language query
            mode: Query mode ("reasoning", "simple")
            max_hops: Maximum hops for multi-hop reasoning
            return_sources: Whether to return source references

        Returns:
            Dict with:
                - answer: The generated answer
                - sources: List of source references
                - entities: List of entities found
                - relations: List of relations found
                - raw_response: Full KAG response

        Raises:
            KAGClientError: If KAG query fails
        """
        log.info(
            "retrieval_started",
            query=query[:100],
            mode=mode,
            max_hops=max_hops,
        )

        try:
            result = await self.kag_client.query(
                query=query,
                knowledge_base=self.settings.KAG_KNOWLEDGE_BASE_NAME,
                mode=mode,
                max_hops=max_hops,
                return_sources=return_sources,
            )

            # Extract structured data
            answer = result.get("answer", "")
            sources = result.get("sources", [])
            entities = result.get("entities", [])
            relations = result.get("relations", [])

            log.info(
                "retrieval_completed",
                sources_count=len(sources),
                entities_count=len(entities),
                query=query[:100],
            )

            return {
                "answer": answer,
                "sources": self._normalize_sources(sources),
                "entities": entities,
                "relations": relations,
                "raw_response": result,
            }

        except KAGClientError as e:
            log.error("retrieval_failed", query=query[:100], error=str(e))
            # Check if we should fallback
            if self.settings.KAG_FALLBACK_TO_LLM_CONTEXT:
                log.warning("retrieval_fallback_to_llm")
                return await self._fallback_to_llm(query)
            raise

    async def ask_simple(self, question: str) -> dict[str, Any]:
        """
        Simple ask interface (less structured than retrieve).

        Args:
            question: Question to ask

        Returns:
            Dict with answer and sources
        """
        log.info("retrieval_ask_started", question=question[:100])

        try:
            result = await self.kag_client.ask(
                question=question,
                knowledge_base=self.settings.KAG_KNOWLEDGE_BASE_NAME,
            )

            return {
                "answer": result.get("answer", ""),
                "sources": self._normalize_sources(result.get("sources", [])),
                "raw_response": result,
            }
        except KAGClientError as e:
            log.error("retrieval_ask_failed", question=question[:100], error=str(e))
            if self.settings.KAG_FALLBACK_TO_LLM_CONTEXT:
                return await self._fallback_to_llm(question)
            raise

    async def reason_complex(self, query: str, atomic_queries: list[str] | None = None) -> dict[str, Any]:
        """
        Reason over knowledge graph with multi-hop reasoning.

        Args:
            query: Complex query requiring reasoning
            atomic_queries: Pre-decomposed atomic queries (optional)

        Returns:
            Dict with reasoning steps and final answer
        """
        log.info("retrieval_reason_started", query=query[:100])

        result = await self.kag_client.reason(
            query=query,
            knowledge_base=self.settings.KAG_KNOWLEDGE_BASE_NAME,
            atomic_queries=atomic_queries,
        )

        return {
            "answer": result.get("answer", ""),
            "reasoning_steps": result.get("reasoning_steps", []),
            "sources": self._normalize_sources(result.get("sources", [])),
            "raw_response": result,
        }

    async def get_sources(self, source_ids: list[str] | None = None, filters: dict | None = None) -> dict[str, Any]:
        """
        Retrieve source references from KAG.

        Args:
            source_ids: List of source IDs to retrieve
            filters: Filters to apply

        Returns:
            Dict with sources
        """
        log.info("retrieval_sources_started", count=len(source_ids) if source_ids else 0)

        result = await self.kag_client.get_sources(
            source_ids=source_ids,
            filters=filters,
        )

        return {
            "sources": self._normalize_sources(result.get("sources", [])),
            "raw_response": result,
        }

    def _normalize_sources(self, sources: list[dict]) -> list[dict]:
        """
        Normalize source references to a consistent format.

        Ensures each source has:
            - source_path
            - start_line / end_line (if available)
            - section_title (if available)
            - chunk_id or entity_id
            - text snippet
        """
        normalized = []
        for src in sources:
            normalized.append({
                "source_path": src.get("source_path", src.get("file_path", "unknown")),
                "start_line": src.get("start_line"),
                "end_line": src.get("end_line"),
                "section_title": src.get("section_title"),
                "chunk_id": src.get("chunk_id", src.get("id")),
                "entity_id": src.get("entity_id"),
                "text_snippet": (src.get("text") or src.get("chunk_text", ""))[:200],
                "relevance": src.get("relevance", 0.0),
            })
        return normalized

    async def _fallback_to_llm(self, query: str) -> dict[str, Any]:
        """
        Fallback to LLM direct query when KAG is unavailable.

        NOTE: This is a simplified fallback. In production, you'd want to:
        1. Gather context from key project files
        2. Use LLM to generate an answer
        3. Clearly mark as "fallback mode"
        """
        log.warning("retrieval_fallback_active", query=query[:100])

        # Placeholder for LLM fallback
        # In real implementation, use app/services/llm_service.py or similar
        return {
            "answer": f"[KAG unavailable - Fallback mode] Unable to answer: {query}",
            "sources": [],
            "entities": [],
            "relations": [],
            "fallback": True,
            "warning": "KAG service unavailable. Using limited fallback mode.",
        }


# Factory function
def get_retrieval_service() -> RetrievalService:
    """Get a RetrievalService instance."""
    return RetrievalService()
