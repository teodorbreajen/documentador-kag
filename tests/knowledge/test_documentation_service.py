"""
Tests for DocumentationService.

Uses mocking to avoid depending on real KAG/OpenSPG services.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.knowledge.services.documentation_service import DocumentationService, get_documentation_service


@pytest.fixture
def service() -> DocumentationService:
    """Provide a DocumentationService instance."""
    return DocumentationService()


# ---------------------------------------------------------------------------
# Generate Documentation Tests
# ---------------------------------------------------------------------------


class TestGenerateDocumentation:
    """Tests for DocumentationService.generate_documentation()."""

    @patch("app.knowledge.services.documentation_service.RetrievalService")
    async def test_generate_readme_success(self, mock_retrieval, service: DocumentationService):
        """Test successful README generation."""
        mock_instance = AsyncMock()
        mock_instance.retrieve.return_value = {
            "answer": "This project is a FastAPI application.",
            "sources": [
                {"source_path": "README.md", "start_line": 1, "text_snippet": "FastAPI"}
            ],
        }
        mock_retrieval.return_value = mock_instance

        result = await service.generate_documentation(mode="readme")

        assert "content" in result
        assert len(result["sources"]) > 0
        assert result["mode"] == "readme"

    @patch("app.knowledge.services.documentation_service.RetrievalService")
    async def test_generate_architecture(self, mock_retrieval, service: DocumentationService):
        """Test architecture documentation generation."""
        mock_instance = AsyncMock()
        mock_instance.retrieve.return_value = {
            "answer": "The system uses microservices architecture.",
            "sources": [
                {"source_path": "app/gateway/main.py", "start_line": 75}
            ],
        }
        mock_retrieval.return_value = mock_instance

        result = await service.generate_documentation(mode="architecture")

        assert result["mode"] == "architecture"
        assert "microservices" in result["content"].lower()

    @patch("app.knowledge.services.documentation_service.RetrievalService")
    async def test_generate_no_sources(self, mock_retrieval, service: DocumentationService):
        """Test generation with no sources found."""
        mock_instance = AsyncMock()
        mock_instance.retrieve.return_value = {
            "answer": "No information found.",
            "sources": [],
        }
        mock_retrieval.return_value = mock_instance

        result = await service.generate_documentation(mode="api")

        assert len(result["sources"]) == 0
        assert len(result["warnings"]) > 0  # Should have warning

    @patch("app.knowledge.services.documentation_service.RetrievalService")
    async def test_generate_kag_error(self, mock_retrieval, service: DocumentationService):
        """Test generation when KAG fails."""
        from app.knowledge.clients.kag_client import KAGClientError

        mock_instance = AsyncMock()
        mock_instance.retrieve.side_effect = KAGClientError("KAG unavailable")
        mock_retrieval.return_value = mock_instance

        # With fallback disabled, should raise
        service.settings.KAG_FALLBACK_TO_LLM_CONTEXT = False

        with pytest.raises(KAGClientError):
            await service.generate_documentation(mode="security")

    @patch("app.knowledge.services.documentation_service.RetrievalService")
    async def test_generate_with_fallback(self, mock_retrieval, service: DocumentationService):
        """Test generation with fallback to LLM."""
        from app.knowledge.clients.kag_client import KAGClientError

        mock_instance = AsyncMock()
        mock_instance.retrieve.side_effect = KAGClientError("KAG unavailable")
        mock_retrieval.return_value = mock_instance

        # With fallback enabled
        service.settings.KAG_FALLBACK_TO_LLM_CONTEXT = True

        result = await service.generate_documentation(mode="installation")

        assert result["fallback"] is True
        assert "KAG unavailable" in result["content"]

    async def test_generate_invalid_mode(self, service: DocumentationService):
        """Test generation with invalid mode."""
        with pytest.raises(ValueError):
            await service.generate_documentation(mode="invalid_mode")


# ---------------------------------------------------------------------------
# Assemble Documentation Tests
# ---------------------------------------------------------------------------


class TestAssembleDocumentation:
    """Tests for _assemble_documentation method."""

    def test_assemble_markdown(self, service: DocumentationService):
        """Test assembling markdown documentation."""
        section_data = {
            "What is this?": {
                "answer": "This is a test project.",
                "sources": [{"source_path": "README.md", "start_line": 1}],
                "has_sources": True,
            }
        }

        result = service._assemble_documentation(
            mode="readme",
            section_data=section_data,
            output_format="markdown",
            extra_context=None,
        )

        assert "# README" in result or "# Readme" in result
        assert "This is a test project." in result

    def test_assemble_latex(self, service: DocumentationService):
        """Test assembling LaTeX documentation."""
        section_data = {
            "Introduction": {
                "answer": "This is the introduction.",
                "sources": [],
                "has_sources": False,
            }
        }

        result = service._assemble_documentation(
            mode="architecture",
            section_data=section_data,
            output_format="latex",
            extra_context=None,
        )

        assert "\\documentclass" in result or "\\section" in result


# ---------------------------------------------------------------------------
# Format References Tests
# ---------------------------------------------------------------------------


class TestFormatReferences:
    """Tests for reference formatting."""

    def test_format_references_markdown(self, service: DocumentationService):
        """Test markdown reference formatting."""
        sources = [
            {"source_path": "app/main.py", "start_line": 10, "text_snippet": "FastAPI app"}
        ]

        result = service._format_references_markdown(sources)

        assert "## References" in result
        assert "app/main.py" in result
        assert "FastAPI app" in result

    def test_format_references_latex(self, service: DocumentationService):
        """Test LaTeX reference formatting."""
        sources = [
            {"source_path": "app/gateway/main.py", "start_line": 139}
        ]

        result = service._format_references_latex(sources)

        assert "\\section*{References}" in result
        assert "app/gateway/main.py" in result

    def test_format_empty_references(self, service: DocumentationService):
        """Test formatting with no references."""
        assert service._format_references_markdown([]) == ""
        assert service._format_references_latex([]) == ""


# ---------------------------------------------------------------------------
# Deduplicate Sources Tests
# ---------------------------------------------------------------------------


class TestDeduplicateSources:
    """Tests for _deduplicate_sources method."""

    def test_no_duplicates(self, service: DocumentationService):
        """Test with no duplicate sources."""
        sources = [
            {"source_path": "file1.py", "start_line": 10},
            {"source_path": "file2.py", "start_line": 20},
        ]

        result = service._deduplicate_sources(sources)

        assert len(result) == 2

    def test_with_duplicates(self, service: DocumentationService):
        """Test removing duplicate sources."""
        sources = [
            {"source_path": "file.py", "start_line": 10},
            {"source_path": "file.py", "start_line": 10},  # Duplicate
            {"source_path": "file.py", "start_line": 20},  # Different line
        ]

        result = service._deduplicate_sources(sources)

        assert len(result) == 2

    def test_empty_sources(self, service: DocumentationService):
        """Test with empty sources."""
        result = service._deduplicate_sources([])
        assert result == []


# ---------------------------------------------------------------------------
# Factory Function Tests
# ---------------------------------------------------------------------------


class TestFactoryFunctions:
    """Tests for factory functions."""

    def test_get_documentation_service(self):
        """Test factory function returns DocumentationService."""
        svc = get_documentation_service()
        assert isinstance(svc, DocumentationService)
