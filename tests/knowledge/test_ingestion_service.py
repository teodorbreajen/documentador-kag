"""
Tests for IngestionService.

Uses mocking to avoid depending on real KAG/OpenSPG services.
"""

import pytest
import hashlib
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch, mock_open
from typing import Any, Dict
from fastapi.testclient import TestClient

from app.knowledge.services.ingestion_service import IngestionService, get_ingestion_service


@pytest.fixture
def service() -> IngestionService:
    """Provide an IngestionService instance."""
    return IngestionService()


@pytest.fixture
def sample_chunks() -> list[Dict[str, Any]]:
    """Provide sample chunks for testing."""
    return [
        {
            "text": "This is a test chunk about FastAPI endpoints.",
            "source_path": "app/gateway/main.py",
            "start_line": 139,
            "end_line": 168,
            "hash": hashlib.sha256(b"test chunk").hexdigest()[:16],
        },
        {
            "text": "Another chunk about circuit breaker implementation.",
            "source_path": "app/gateway/main.py",
            "start_line": 30,
            "end_line": 50,
            "hash": hashlib.sha256(b"another chunk").hexdigest()[:16],
        },
    ]


# ---------------------------------------------------------------------------
# File Reading Tests
# ---------------------------------------------------------------------------


class TestReadFileContent:
    """Tests for _read_file_content method."""

    def test_read_text_file(self, service: IngestionService, tmp_path: Path):
        """Test reading a text file."""
        file_path = tmp_path / "test.py"
        file_path.write_text("print('Hello, World!')")

        content = service._read_file_content(file_path)
        assert content == "print('Hello, World!')"

    def test_read_nonexistent_file(self, service: IngestionService, tmp_path: Path):
        """Test reading a file that doesn't exist."""
        file_path = tmp_path / "nonexistent.py"
        content = service._read_file_content(file_path)
        assert content is None

    def test_read_unsupported_type(self, service: IngestionService, tmp_path: Path):
        """Test reading an unsupported file type (simulated)."""
        file_path = tmp_path / "test.pdf"
        file_path.write_bytes(b"%PDF-1.4...")  # Fake PDF

        # PDF reading is not implemented, should return None
        content = service._read_file_content(file_path)
        assert content is None


# ---------------------------------------------------------------------------
# Chunking Tests
# ---------------------------------------------------------------------------


class TestSplitIntoChunks:
    """Tests for _split_into_chunks method."""

    def test_single_chunk_small_text(self, service: IngestionService):
        """Test that small text becomes a single chunk."""
        text = "This is a short text."
        chunks = service._split_into_chunks(text, "test.txt")

        assert len(chunks) == 1
        assert chunks[0]["text"] == text
        assert chunks[0]["start_line"] == 1

    def test_multiple_chunks_large_text(self, service: IngestionService):
        """Test that large text is split into multiple chunks."""
        # Create text larger than max_chars (default 2500)
        lines = ["Line " + str(i) for i in range(200)]
        text = "\n".join(lines)

        chunks = service._split_into_chunks(text, "test.txt")

        assert len(chunks) > 1
        # Check that all text is covered
        reconstructed = "\n".join(c["text"] for c in chunks)
        assert reconstructed == text

    def test_chunk_metadata(self, service: IngestionService):
        """Test that chunks have correct metadata."""
        lines = ["Line " + str(i) for i in range(50)]
        text = "\n".join(lines)

        chunks = service._split_into_chunks(text, "app/test.py")

        for chunk in chunks:
            assert "text" in chunk
            assert "source_path" in chunk
            assert "start_line" in chunk
            assert "end_line" in chunk
            assert "hash" in chunk
            assert chunk["source_path"] == "app/test.py"


# ---------------------------------------------------------------------------
# File Filtering Tests
# ---------------------------------------------------------------------------


class TestFileFiltering:
    """Tests for file inclusion/exclusion logic."""

    def test_allowed_extension(self, service: IngestionService, tmp_path: Path):
        """Test that allowed extensions are included."""
        for ext in [".py", ".md", ".txt", ".yml", ".json"]:
            file_path = tmp_path / f"test{ext}"
            file_path.touch()
            assert service._should_include_file(file_path) is True

    def test_disallowed_extension(self, service: IngestionService, tmp_path: Path):
        """Test that disallowed extensions are excluded."""
        file_path = tmp_path / "test.exe"
        file_path.touch()
        assert service._should_include_file(file_path) is False

    def test_excluded_directory(self, service: IngestionService):
        """Test that excluded directories are skipped."""
        dir_path = Path("some/path/.git/config")
        assert service._should_exclude_dir(dir_path) is True

        dir_path = Path("app/gateway/main.py")
        assert service._should_exclude_dir(dir_path) is False


# ---------------------------------------------------------------------------
# SHA256 Calculation Tests
# ---------------------------------------------------------------------------


class TestSHA256Calculation:
    """Tests for _calculate_sha256 method."""

    def test_calculate_sha256(self, service: IngestionService, tmp_path: Path):
        """Test SHA256 calculation."""
        file_path = tmp_path / "test.txt"
        file_path.write_text("Test content")

        hash_val = service._calculate_sha256(file_path)
        assert hash_val != ""
        assert len(hash_val) == 64  # SHA256 is 64 hex chars

    def test_same_content_same_hash(self, service: IngestionService, tmp_path: Path):
        """Test that same content produces same hash."""
        file1 = tmp_path / "file1.txt"
        file2 = tmp_path / "file2.txt"
        content = "Identical content"
        file1.write_text(content)
        file2.write_text(content)

        assert service._calculate_sha256(file1) == service._calculate_sha256(file2)


# ---------------------------------------------------------------------------
# Ingestion Service Tests
# ---------------------------------------------------------------------------


class TestIngestFromSourceRoot:
    """Tests for ingest_from_source_root method."""

    @patch("pathlib.Path.rglob")
    @patch("pathlib.Path.exists")
    async def test_ingest_success(self, mock_exists, mock_rglob, service: IngestionService, tmp_path: Path):
        """Test successful ingestion."""
        # Mock file discovery
        mock_file = MagicMock()
        mock_file.is_file.return_value = True
        mock_file.suffix = ".py"
        mock_file.parent = tmp_path
        mock_file.__str__ = lambda self: str(tmp_path / "test.py")
        mock_rglob.return_value = [mock_file]

        mock_exists.return_value = True

        # Mock file reading
        with patch.object(service, "_read_file_content", return_value="Test content"):
            with patch.object(service, "_queue_indexing_job"):
                with patch.object(service, "_upload_to_minio"):
                    result = await service.ingest_from_source_root(source_root=str(tmp_path))

                    assert "files_processed" in result
                    assert "chunks_created" in result

    async def test_ingest_nonexistent_root(self, service: IngestionService):
        """Test ingestion with nonexistent root."""
        with pytest.raises(ValueError):
            await service.ingest_from_source_root(source_root="/nonexistent/path")


# ---------------------------------------------------------------------------
# Factory Function Tests
# ---------------------------------------------------------------------------


class TestFactoryFunctions:
    """Tests for factory functions."""

    def test_get_ingestion_service(self):
        """Test factory function returns IngestionService."""
        svc = get_ingestion_service()
        assert isinstance(svc, IngestionService)
