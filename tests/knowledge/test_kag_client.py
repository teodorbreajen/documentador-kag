"""
Tests for KAGClient.

Uses mocking to avoid depending on real KAG/OpenSPG service.
Follows patterns from tests/test_gateway_integration.py.
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock

import httpx

from app.knowledge.clients.kag_client import (
    KAGClient,
    KAGClientError,
    KAGTimeoutError,
    KAGEndpoints,
    get_kag_client,
)


@pytest.fixture
def client() -> KAGClient:
    """Provide a KAGClient instance with discovery disabled."""
    return KAGClient(discover=False)


@pytest.fixture
def mock_async_client():
    """Mock httpx.AsyncClient for testing."""
    with patch("httpx.AsyncClient") as mock:
        instance = AsyncMock()
        mock.return_value.__aenter__.return_value = instance
        yield instance


# ---------------------------------------------------------------------------
# Health Check Tests
# ---------------------------------------------------------------------------


class TestHealthCheck:
    """Tests for KAGClient.health_check()."""

    async def test_health_check_success(self, client, mock_async_client):
        """Test successful health check."""
        mock_async_client.get.return_value = MagicMock(
            status_code=200,
            json=lambda: {"status": "healthy"},
        )

        with patch.object(client, "_ensure_endpoints") as mock_endpoints:
            mock_endpoints.return_value = KAGEndpoints(
                base_url="http://localhost:8887",
                health="/health",
            )

            result = await client.health_check()
            assert result["status"] == "healthy"

    async def test_health_check_failure(self, client, mock_async_client):
        """Test health check when KAG is down."""
        mock_async_client.get.side_effect = httpx.ConnectError("Connection refused")

        with pytest.raises(KAGClientError):
            await client.health_check()

    async def test_health_check_timeout(self, client, mock_async_client):
        """Test health check timeout."""
        mock_async_client.get.side_effect = httpx.TimeoutException("Timeout")

        with pytest.raises(KAGTimeoutError):
            await client.health_check()


# ---------------------------------------------------------------------------
# Query Tests
# ---------------------------------------------------------------------------


class TestQuery:
    """Tests for KAGClient.query()."""

    async def test_query_success(self, client, mock_async_client):
        """Test successful query."""
        mock_response = MagicMock(
            status_code=200,
            json=lambda: {
                "answer": "The gateway exposes 3 endpoints.",
                "sources": [{"source_path": "app/gateway/main.py"}],
                "entities": [],
                "relations": [],
            },
        )
        mock_async_client.post.return_value = mock_response

        with patch.object(client, "_ensure_endpoints") as mock_endpoints:
            mock_endpoints.return_value = KAGEndpoints(
                base_url="http://localhost:8887",
                query="/api/v1/query",
            )

            result = await client.query(query="What endpoints exist?")
            assert "gateway" in result["answer"].lower()
            assert len(result["sources"]) > 0

    async def test_query_kag_error(self, client, mock_async_client):
        """Test query when KAG returns error."""
        mock_response = MagicMock(
            status_code=500,
            text="Internal Server Error",
        )
        mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "500 Server Error", request=MagicMock(), response=mock_response
        )
        mock_async_client.post.return_value = mock_response

        with pytest.raises(KAGClientError):
            await client.query(query="Test query")

    async def test_query_timeout(self, client, mock_async_client):
        """Test query timeout."""
        mock_async_client.post.side_effect = httpx.TimeoutException("Timeout")

        with pytest.raises(KAGTimeoutError):
            await client.query(query="Test query")


# ---------------------------------------------------------------------------
# Index Document Tests
# ---------------------------------------------------------------------------


class TestIndexDocument:
    """Tests for KAGClient.index_document()."""

    async def test_index_document_success(self, client, mock_async_client):
        """Test successful document indexing."""
        mock_response = MagicMock(
            status_code=200,
            json=lambda: {"status": "indexed", "knowledge_units_created": 5},
        )
        mock_async_client.post.return_value = mock_response

        with patch.object(client, "_ensure_endpoints") as mock_endpoints:
            mock_endpoints.return_value = KAGEndpoints(
                base_url="http://localhost:8887",
                index_document="/api/v1/index",
            )

            result = await client.index_document(
                knowledge_base="test-kb",
                chunks=[{"text": "test", "source_path": "test.py"}],
            )
            assert result["status"] == "indexed"


# ---------------------------------------------------------------------------
# Retry Logic Tests
# ---------------------------------------------------------------------------


class TestRetryLogic:
    """Tests for retry mechanism."""

    async def test_retry_on_timeout(self, client, mock_async_client):
        """Test that retries happen on timeout."""
        # First two calls timeout, third succeeds
        mock_async_client.post.side_effect = [
            httpx.TimeoutException("Timeout 1"),
            httpx.TimeoutException("Timeout 2"),
            MagicMock(
                status_code=200,
                json=lambda: {"answer": "Success after retries"},
            ),
        ]

        # Set retries to 3
        client.settings.KAG_RETRY_ATTEMPTS = 3

        result = await client.query(query="Test with retries")
        assert "Success" in result["answer"]

    async def test_max_retries_exceeded(self, client, mock_async_client):
        """Test that exception is raised after max retries."""
        mock_async_client.post.side_effect = httpx.TimeoutException("Always timeout")

        client.settings.KAG_RETRY_ATTEMPTS = 2

        with pytest.raises(KAGTimeoutError):
            await client.query(query="Test")


# ---------------------------------------------------------------------------
# Endpoint Discovery Tests
# ---------------------------------------------------------------------------


class TestEndpointDiscovery:
    """Tests for KAGAPIDiscovery."""

    async def test_discovery_with_openapi(self):
        """Test endpoint discovery via OpenAPI spec."""
        mock_response = MagicMock(
            status_code=200,
            json=lambda: {
                "paths": {
                    "/health": {},
                    "/api/v1/query": {},
                    "/api/v1/index": {},
                }
            },
        )

        with patch("httpx.AsyncClient") as mock_client:
            instance = AsyncMock()
            instance.get.return_value = mock_response
            mock_client.return_value.__aenter__.return_value = instance

            from app.knowledge.clients.kag_client import KAGAPIDiscovery

            discovery = KAGAPIDiscovery("http://localhost:8887")
            endpoints = await discovery.discover()

            assert endpoints.health == "/health"
            assert endpoints.query == "/api/v1/query"
            assert endpoints.index_document == "/api/v1/index"


# ---------------------------------------------------------------------------
# Factory Function Tests
# ---------------------------------------------------------------------------


class TestFactoryFunctions:
    """Tests for factory functions."""

    def test_get_kag_client(self):
        """Test factory function returns KAGClient."""
        client = get_kag_client()
        assert isinstance(client, KAGClient)

    def test_get_kag_client_with_discovery(self):
        """Test factory function with discovery enabled."""
        client = get_kag_client(discover=True)
        assert client._discover_on_init is True
