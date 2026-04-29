"""
Source Resolver for KAG Knowledge Base.

Resolves source references and maps them to original files/chunks.
Provides utility functions to locate and validate source paths.
"""

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import structlog

from app.knowledge.config import get_settings

log = structlog.get_logger(__name__)


class SourceResolver:
    """
    Resolves source references for KAG.
    
    Responsibilities:
    - Validate source paths
    - Resolve relative paths to absolute
    - Check if source exists
    - Extract metadata from source path
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    def resolve_path(self, source_path: str) -> Optional[Path]:
        """
        Resolve a source path to an absolute Path object.
        
        Args:
            source_path: Source path (relative or absolute)
            
        Returns:
            Path object if valid, None otherwise
        """
        if not source_path:
            return None

        path = Path(source_path)
        
        # If relative, make absolute based on project root
        if not path.is_absolute():
            root = Path(self.settings.DOC_SOURCE_ROOT).resolve()
            path = root / path

        # Resolve to canonical path
        try:
            path = path.resolve()
            return path if path.exists() else None
        except Exception as e:
            log.warning("source_resolver_resolve_failed", path=source_path, error=str(e))
            return None

    def validate_path(self, path: Path) -> bool:
        """
        Validate that a path is safe (no path traversal).
        
        Args:
            path: Path to validate
            
        Returns:
            True if safe, False otherwise
        """
        try:
            # Check for path traversal attempts
            path_str = str(path)
            if ".." in path_str or "~" in path_str:
                return False
            
            # Check if path is within allowed roots
            root = Path(self.settings.DOC_SOURCE_ROOT).resolve()
            resolved = path.resolve()
            
            # Ensure path is within project root
            if not str(resolved).startswith(str(root)):
                return False
                
            return True
        except Exception:
            return False

    def get_source_metadata(self, source_path: str) -> Dict[str, Any]:
        """
        Get metadata about a source file.
        
        Returns:
            Dict with: size, extension, language, exists, etc.
        """
        path = self.resolve_path(source_path)
        
        if not path or not path.exists():
            return {"exists": False}
            
        return {
            "exists": True,
            "path": str(path),
            "size": path.stat().st_size,
            "extension": path.suffix,
            "language": self._guess_language(path),
            "is_file": path.is_file(),
            "is_dir": path.is_dir(),
            "modified": path.stat().st_mtime,
        }

    def _guess_language(self, path: Path) -> str:
        """Guess programming language from file extension."""
        ext = path.suffix.lower()
        mapping = {
            ".py": "python",
            ".js": "javascript",
            ".ts": "typescript",
            ".md": "markdown",
            ".yml": "yaml",
            ".yaml": "yaml",
            ".toml": "toml",
            ".json": "json",
            ".tex": "latex",
            ".html": "html",
            ".css": "css",
        }
        return mapping.get(ext, "unknown")

    def find_source_by_id(self, source_id: str) -> Optional[Dict[str, Any]]:
        """
        Find a source by its ID (e.g., "file:app/main.py").
        
        Args:
            source_id: Source ID in format "type:path"
            
        Returns:
            Source metadata if found
        """
        if ":" not in source_id:
            return None
            
        source_type, path_str = source_id.split(":", 1)
        
        if source_type == "file" or source_type == "chunk":
            metadata = self.get_source_metadata(path_str)
            if metadata.get("exists"):
                return {
                    "source_id": source_id,
                    "type": source_type,
                    **metadata,
                }
                
        return None


# Factory function
def get_source_resolver() -> SourceResolver:
    """Get a SourceResolver instance."""
    return SourceResolver()
