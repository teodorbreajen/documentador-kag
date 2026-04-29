"""
Tests for RetrievalService.

Uses mocking to avoid depending on real KAG/OpenSPG services.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.knowledge.services.retrieval_service import RetrievalService, get_retrieval_service


@pytest.fixture
def service() -> RetrievalService:
    """Provide a RetrievalService instance."""
    return RetrievalService()


# ---------------------------------------------------------------------------
# Query Tests
# ---------------------------------------------------------------------------


class TestRetrieve:
    """Tests for RetrievalService.retrieve()."""

    @patch("app.knowledge.services.retrieval_service.KAGClient")
    async def test_retrieve_success(self, mock_kag_client, service: RetrievalService):
        """Test successful retrieval."""
        mock_instance = AsyncMock()
        mock_instance.query.return_value = {
            "answer": "The gateway exposes 3 endpoints.",
            "sources": [
                {"source_path": "app/gateway/main.py", "start_line": 139, "text_snippet": "POST /api/v1/estimate"}
            ],
            "entities": [],
            "relations": [],
        }
        mock_kag_client.return_value = mock_instance

        result = await service.retrieve(query="What endpoints exist?")

        assert "gateway" in result["answer"].lower()
        assert len(result["sources"]) > 0
        assert result["sources"][0]["source_path"] == "app/gateway/main.py"

    @patch("app.knowledge.services.retrieval_service.KAGClient")
    async def test_retrieve_no_sources(self, mock_kag_client, service: RetrievalService):
        """Test retrieval with no sources found."""
        mock_instance = AsyncMock()
        mock_instance.query.return_value = {
            "answer": "No information found.",
            "sources": [],
            "entities": [],
            "relations": [],
        }
        mock_kag_client.return_value = mock_instance

        result = await service.retrieve(query="Unknown topic")

        assert result["sources"] == []

    @patch("app.knowledge.services.retrieval_service.KAGClient")
    async def test_retrieve_kag_error_fallback(self, mock_kag_client, service: RetrievalService):
        """Test fallback when KAG fails."""
        from app.knowledge.clients.kag_client import KAGClientError

        mock_instance = AsyncMock()
        mock_instance.query.side_effect = KAGClientError("KAG unavailable")
        mock_kag_client.return_value = mock_instance

        # With fallback enabled
        service.settings.KAG_FALLBACK_TO_LLM_CONTEXT = True

        result = await service.retrieve(query="Test query")

        assert result["fallback"] is True
        assert "KAG unavailable" in result["answer"]

    @patch("app.knowledge.services.retrieval_service.KAGClient")
    async def test_retrieve_with_mode(self, mock_kag_client, service: RetrievalService):
        """Test retrieval with different modes."""
        mock_instance = AsyncMock()
        mock_instance.query.return_value = {"answer": "Answer", "sources": []}
        mock_kag_client.return_value = mock_instance

        await service.retrieve(query="Test", mode="simple", max_hops=1)

        mock_instance.query.assert_called_once()
        call_args = mock_instance.query.call_args
        assert call_args[1]["mode"] == "simple"
        assert call_args[1]["max_hops"] == 1


# ---------------------------------------------------------------------------
# Normalize Sources Tests
# ---------------------------------------------------------------------------


class TestNormalizeSources:
    """Tests for _normalize_sources method."""

    def test_normalize_empty(self, service: RetrievalService):
        """Test normalizing empty sources."""
        result = service._normalize_sources([])
        assert result == []

    def test_normalize_with_data(self, service: RetrievalService):
        """Test normalizing sources with all fields."""
        sources = [
            {
                "source_path": "app/main.py",
                "start_line": 10,
                "end_line": 20,
                "section_title": "Introduction",
                "chunk_id": "chunk123",
                "entity_id": "file:app/main.py",
                "text": "Some text here",
                "relevance": 0.95,
            }
        ]

        result = service._normalize_sources(sources)

        assert len(result) == 1
        assert result[0]["source_path"] == "app/main.py"
        assert result[0]["start_line"] == 10
        assert result[0]["end_line"] == 20
        assert result[0]["relevance"] == 0.95

    def test_normalize_missing_fields(self, service: RetrievalService):
        """Test normalizing sources with missing fields."""
        sources = [
            {"source_path": "app/test.py"}  # Only path provided
        ]

        result = service._normalize_sources(sources)

        assert result[0]["start_line"] is None
        assert result[0]["end_line"] is None
        assert result[0]["text_snippet"] == ""


# ---------------------------------------------------------------------------
# Ask Simple Tests
# ---------------------------------------------------------------------------


class TestAskSimple:
    """Tests for RetrievalService.ask_simple()."""

    @patch("app.knowledge.services.retrieval_service.KAGClient")
    async def test_ask_success(self, mock_kag_client, service: RetrievalService):
        """Test simple ask."""
        mock_instance = AsyncMock()
        mock_instance.ask.return_value = {
            "answer": "Simple answer here.",
            "sources": [{"source_path": "test.py"}],
        }
        mock_kag_client.return_value = mock_instance

        result = await service.ask_simple(question="What is this?")

        assert "answer" in result
        assert len(result["sources"]) > 0


# ---------------------------------------------------------------------------
# Reason Complex Tests
# ---------------------------------------------------------------------------


class TestReasonComplex:
    """Tests for RetrievalService.reason_complex()."""

    @patch("app.knowledge.services.retrieval_service.KAGClient")
    async def test_reason_success(self, mock_kag_client, service: RetrievalService):
        """Test complex reasoning."""
        mock_instance = AsyncMock()
        mock_instance.reason.return_value = {
            "answer": "Reasoning answer.",
            "reasoning_steps": ["Step 1", "Step 2"],
            "sources": [],
        }
        mock_kag_client.return_value = mock_instance

        result = await service.reason_complex(query="Complex question")

        assert "reasoning_steps" in result
        assert len(result["reasoning_steps"]) == 2


# ---------------------------------------------------------------------------
# Get Sources Tests
# ---------------------------------------------------------------------------


class TestGetSources:
    """Tests for RetrievalService.get_sources()."""

    @patch("app.knowledge.services.retrieval_service.KAGClient")
    async def test_get_sources_by_ids(self, mock_kag_client, service: RetrievalService):
        """Test retrieving sources by IDs."""
        mock_instance = AsyncMock()
        mock_instance.get_sources.return_value = {
            "sources": [
                {"source_path": "file1.py", "text": "content1"},
                {"source_path": "file2.py", "text": "content2"},
            ]
        }
        mock_kag_client.return_value = mock_instance

        result = await service.get_sources(source_ids=["chunk1", "chunk2"])

        assert len(result["sources"]) == 2

    @patch("app.knowledge.services.retrieval_service.KAGClient")
    async def test_get_sources_with_filters(self, mock_kag_client, service: RetrievalService):
        """Test retrieving sources with filters."""
        mock_instance = AsyncMock()
        mock_instance.get_sources.return_value = {"sources": []}
        mock_kag_client.return_value = mock_instance

        await service.get_sources(filters={"source_path": "app/gateway"})

        call_args = mock_instance.get_sources.call_args
        assert "filters" in call_args[1]


# ---------------------------------------------------------------------------
# Factory Function Tests
# ---------------------------------------------------------------------------


class TestFactoryFunctions:
    """Tests for factory functions."""

    def test_get_retrieval_service(self):
        """Test factory function returns RetrievalService."""
        svc = get_retrieval_service()
        assert isinstance(svc, RetrievalService)
