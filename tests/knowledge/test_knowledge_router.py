"""
Tests for Knowledge Router (KAG endpoints).

Uses FastAPI TestClient to test endpoints.
Follows patterns from tests/test_gateway_integration.py.
"""

import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, MagicMock, patch


# We need to mock the services before importing the router
# to avoid actual KAG connections during tests
@pytest.fixture(autouse=True)
def mock_services():
    """Mock all KAG services before each test."""
    with patch("app.knowledge.routers.knowledge.get_ingestion_service") as m1, \
         patch("app.knowledge.routers.knowledge.get_retrieval_service") as m2, \
         patch("app.knowledge.routers.knowledge.get_documentation_service") as m3, \
         patch("app.knowledge.routers.knowledge.get_kag_client") as m4:

        # Setup mock services
        ingest_svc = AsyncMock()
        ingest_svc.ingest_from_source_root.return_value = {
            "status": "queued",
            "files_processed": 5,
            "chunks_created": 50,
            "failed_files": [],
        }
        m1.return_value = ingest_svc

        retrieval_svc = AsyncMock()
        retrieval_svc.retrieve.return_value = {
            "answer": "Test answer.",
            "sources": [{"source_path": "test.py", "start_line": 1}],
            "entities": [],
            "relations": [],
        }
        m2.return_value = retrieval_svc

        doc_svc = AsyncMock()
        doc_svc.generate_documentation.return_value = {
            "content": "# Test Documentation\n\nThis is a test.",
            "sources": [{"source_path": "test.py"}],
            "mode": "readme",
            "warnings": [],
        }
        m3.return_value = doc_svc

        kag_client = AsyncMock()
        kag_client.health_check.return_value = {"status": "healthy"}
        m4.return_value = kag_client

        yield


@pytest.fixture
def client():
    """Provide a FastAPI test client with KAG router."""
    # Import here to use mocked services
    from app.knowledge.routers.knowledge import get_knowledge_router

    from fastapi import FastAPI

    app = FastAPI()
    app.include_router(get_knowledge_router())

    return TestClient(app)


# ---------------------------------------------------------------------------
# Health Check Tests
# ---------------------------------------------------------------------------


class TestHealthCheck:
    """Tests for GET /api/v1/kag/health."""

    def test_health_check_success(self, client: TestClient):
        """Test successful health check."""
        response = client.get("/api/v1/kag/health")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert data["service"] == "kag"

    def test_health_check_disabled(self, client: TestClient):
        """Test health check when KAG is disabled."""
        with patch("app.knowledge.routers.knowledge.get_settings") as mock_settings:
            mock_settings.return_value.KAG_ENABLED = False

            response = client.get("/api/v1/kag/health")
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "disabled"


# ---------------------------------------------------------------------------
# Ingestion Tests
# ---------------------------------------------------------------------------


class TestIngestDocuments:
    """Tests for POST /api/v1/kag/ingest."""

    def test_ingest_success(self, client: TestClient):
        """Test successful document ingestion."""
        response = client.post(
            "/api/v1/kag/ingest",
            json={"source_root": ".", "force_reindex": False},
        )
        assert response.status_code == 202
        data = response.json()
        assert data["status"] == "queued"
        assert "files_processed" in data

    def test_ingest_disabled(self, client: TestClient):
        """Test ingestion when KAG is disabled."""
        with patch("app.knowledge.routers.knowledge.get_settings") as mock_settings:
            mock_settings.return_value.KAG_ENABLED = False

            response = client.post(
                "/api/v1/kag/ingest",
                json={"source_root": "."},
            )
            assert response.status_code == 503

    def test_ingest_ingestion_disabled(self, client: TestClient):
        """Test ingestion when DOC_INGESTION_ENABLED is False."""
        with patch("app.knowledge.routers.knowledge.get_settings") as mock_settings:
            mock_settings.return_value.KAG_INGESTION_ENABLED = False

            response = client.post(
                "/api/v1/kag/ingest",
                json={"source_root": "."},
            )
            assert response.status_code == 503


# ---------------------------------------------------------------------------
# Query Tests
# ---------------------------------------------------------------------------


class TestQuery:
    """Tests for POST /api/v1/kag/query."""

    def test_query_success(self, client: TestClient):
        """Test successful query."""
        response = client.post(
            "/api/v1/kag/query",
            json={"query": "What endpoints exist?", "mode": "reasoning"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "answer" in data
        assert len(data["sources"]) > 0

    def test_query_empty(self, client: TestClient):
        """Test query with empty query."""
        response = client.post(
            "/api/v1/kag/query",
            json={"query": ""},
        )
        assert response.status_code == 422  # Validation error

    def test_query_disabled(self, client: TestClient):
        """Test query when KAG is disabled."""
        with patch("app.knowledge.routers.knowledge.get_settings") as mock_settings:
            mock_settings.return_value.KAG_ENABLED = False

            response = client.post(
                "/api/v1/kag/query",
                json={"query": "test"},
            )
            assert response.status_code == 503


# ---------------------------------------------------------------------------
# Generate Documentation Tests
# ---------------------------------------------------------------------------


class TestGenerateDocumentation:
    """Tests for POST /api/v1/kag/generate-doc."""

    def test_generate_readme(self, client: TestClient):
        """Test README generation."""
        response = client.post(
            "/api/v1/kag/generate-doc",
            json={"mode": "readme", "output_format": "markdown"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "content" in data
        assert data["mode"] == "readme"

    def test_generate_invalid_mode(self, client: TestClient):
        """Test generation with invalid mode."""
        response = client.post(
            "/api/v1/kag/generate-doc",
            json={"mode": "invalid_mode"},
        )
        assert response.status_code == 400

    def test_generate_disabled(self, client: TestClient):
        """Test generation when KAG is disabled."""
        with patch("app.knowledge.routers.knowledge.get_settings") as mock_settings:
            mock_settings.return_value.KAG_ENABLED = False

            response = client.post(
                "/api/v1/kag/generate-doc",
                json={"mode": "readme"},
            )
            assert response.status_code == 503


# ---------------------------------------------------------------------------
# Job Status Tests
# ---------------------------------------------------------------------------


class TestJobStatus:
    """Tests for GET /api/v1/kag/jobs/{job_id}."""

    def test_job_status(self, client: TestClient):
        """Test job status check."""
        response = client.get("/api/v1/kag/jobs/test-job-123")
        assert response.status_code == 200
        data = response.json()
        assert "job_id" in data
        assert "status" in data


# ---------------------------------------------------------------------------
# Source Reference Tests
# ---------------------------------------------------------------------------


class TestSourceReference:
    """Tests for GET /api/v1/kag/sources/{source_id}."""

    def test_source_reference(self, client: TestClient):
        """Test source reference retrieval."""
        response = client.get("/api/v1/kag/sources/chunk123")
        # Might return 404 if not found in mock, but endpoint should work
        assert response.status_code in [200, 404]
