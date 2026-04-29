"""
Schema Mapper for KAG Knowledge Base.

Maps ingested documents/chunks to KAG-compatible KnowledgeUnit structures
based on the schema defined in KAG_SCHEMA.md.

Responsibilities:
- Map file types to appropriate KAG entities
- Extract entities (Module, File, Class, Function, Endpoint, etc.)
- Build relations between entities
- Handle different file types (Python, YAML, Markdown, LaTeX, etc.)
"""

import ast
import logging
import re
from pathlib import Path
from typing import Any

import structlog

from app.knowledge.config import get_settings

log = structlog.get_logger(__name__)


class SchemaMapper:
    """
    Maps ingested documents to KAG KnowledgeUnit structures.

    Based on the schema defined in docs/KAG_SCHEMA.md.
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    async def map_to_kag(
        self,
        file_path: str | None = None,
        chunks: list[dict[str, Any]] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """
        Map ingested file + chunks to KAG KnowledgeUnits and relations.

        Returns:
            Tuple of (knowledge_units, relations)
        """
        chunks = chunks or []
        metadata = metadata or {}
        knowledge_units = []
        relations = []

        if not file_path:
            return knowledge_units, relations

        file_path_obj = Path(file_path)
        suffix = file_path_obj.suffix.lower()

        # Map based on file type
        if suffix == ".py":
            units, rels = await self._map_python_file(file_path, chunks, metadata)
        elif suffix in [".md", ".markdown"]:
            units, rels = await self._map_markdown_file(file_path, chunks, metadata)
        elif suffix in [".yml", ".yaml"]:
            units, rels = await self._map_yaml_file(file_path, chunks, metadata)
        elif suffix == ".toml":
            units, rels = await self._map_toml_file(file_path, chunks, metadata)
        elif suffix == ".tex":
            units, rels = await self._map_latex_file(file_path, chunks, metadata)
        elif suffix in [".json"]:
            units, rels = await self._map_json_file(file_path, chunks, metadata)
        else:
            # Generic file mapping
            units, rels = await self._map_generic_file(file_path, chunks, metadata)

        knowledge_units.extend(units)
        relations.extend(rels)

        # Always add the File entity
        file_unit = self._create_file_entity(file_path, chunks, metadata)
        if file_unit:
            knowledge_units.append(file_unit)

        return knowledge_units, relations

    async def map_chunk_to_kag(
        self,
        chunk: dict[str, Any],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """
        Map a single chunk to KAG structures.

        Returns:
            Tuple of (knowledge_units, relations)
        """
        knowledge_units = []
        relations = []

        # Create a Chunk KnowledgeUnit
        chunk_unit = {
            "id": f"chunk:{chunk.get('hash', 'unknown')}",
            "type": "chunk",
            "name": f"chunk_{chunk.get('source_path', 'unknown')}",
            "text": chunk.get("text", ""),
            "source_path": chunk.get("source_path", ""),
            "start_line": chunk.get("start_line", 0),
            "end_line": chunk.get("end_line", 0),
            "hash": chunk.get("hash", ""),
            "metadata": {},
        }
        knowledge_units.append(chunk_unit)

        return knowledge_units, relations

    # -----------------------------------------------------------------------
    # Python File Mapping
    # -----------------------------------------------------------------------

    async def _map_python_file(
        self,
        file_path: str,
        chunks: list[dict],
        metadata: dict,
    ) -> tuple[list[dict], list[dict]]:
        """Map a Python file to KAG entities."""
        knowledge_units = []
        relations = []

        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()

            tree = ast.parse(content)

            # Extract module name from path
            path_obj = Path(file_path)
            module_name = ".".join(path_obj.with_suffix("").parts)

            # Check if it's a FastAPI file (look for app = FastAPI())
            is_fastapi = "FastAPI" in content or "fastapi" in content.lower()

            # Walk AST
            for node in ast.walk(tree):
                # Classes
                if isinstance(node, ast.ClassDef):
                    class_unit = {
                        "id": f"class:{module_name}.{node.name}",
                        "type": "class",
                        "name": node.name,
                        "module": module_name,
                        "file_path": file_path,
                        "bases": [ast.dump(b) for b in node.bases],
                        "methods": [m.name for m in node.body if isinstance(m, ast.FunctionDef)],
                        "source_path": file_path,
                        "metadata": {"line": node.lineno},
                    }
                    knowledge_units.append(class_unit)

                    # Relation: File DEFINES Class
                    relations.append({
                        "subject": f"file:{file_path}",
                        "predicate": "DEFINES",
                        "object": f"class:{module_name}.{node.name}",
                    })

                    # Methods
                    for item in node.body:
                        if isinstance(item, ast.FunctionDef):
                            method_unit = {
                                "id": f"method:{module_name}.{node.name}.{item.name}",
                                "type": "method",
                                "name": item.name,
                                "class_id": f"class:{module_name}.{node.name}",
                                "file_path": file_path,
                                "line_start": item.lineno,
                                "source_path": file_path,
                                "metadata": {},
                            }
                            knowledge_units.append(method_unit)

                            # Relation: Class HAS_METHOD Method
                            relations.append({
                                "subject": f"class:{module_name}.{node.name}",
                                "predicate": "HAS_METHOD",
                                "object": f"method:{module_name}.{node.name}.{item.name}",
                            })

                # Top-level functions
                elif isinstance(node, ast.FunctionDef) and node.col_offset == 0:
                    func_unit = {
                        "id": f"func:{module_name}.{node.name}",
                        "type": "function",
                        "name": node.name,
                        "file_path": file_path,
                        "line_start": node.lineno,
                        "parameters": [a.arg for a in node.args.args],
                        "source_path": file_path,
                        "metadata": {"async": isinstance(node, ast.AsyncFunctionDef)},
                    }
                    knowledge_units.append(func_unit)

                    # Relation: File DEFINES Function
                    relations.append({
                        "subject": f"file:{file_path}",
                        "predicate": "DEFINES",
                        "object": f"func:{module_name}.{node.name}",
                    })

                    # Detect FastAPI endpoints
                    if is_fastapi:
                        for decorator in node.decorator_list:
                            if isinstance(decorator, ast.Call):
                                func_name = ""
                                if isinstance(decorator.func, ast.Attribute):
                                    func_name = decorator.func.attr
                                elif isinstance(decorator.func, ast.Name):
                                    func_name = decorator.func.id

                                if func_name in ["get", "post", "put", "delete", "patch"]:
                                    # Extract path from decorator args
                                    path = "/unknown"
                                    for kw in decorator.keywords:
                                        if kw.arg == "path":
                                            if isinstance(kw.value, ast.Constant):
                                                path = kw.value.value

                                    endpoint_unit = {
                                        "id": f"endpoint:{func_name.upper()}:{path}",
                                        "type": "endpoint",
                                        "name": path,
                                        "method": func_name.upper(),
                                        "path": path,
                                        "service": self._guess_service_name(file_path),
                                        "auth_required": "internal" in path.lower()
                                        or "auth" in path.lower(),
                                        "file_path": file_path,
                                        "line_start": node.lineno,
                                        "source_path": file_path,
                                        "metadata": {"function": node.name},
                                    }
                                    knowledge_units.append(endpoint_unit)

        except SyntaxError as e:
            log.warning("schema_mapper_python_syntax_error", file=file_path, error=str(e))
        except Exception as e:
            log.error("schema_mapper_python_error", file=file_path, error=str(e))

        return knowledge_units, relations

    # -----------------------------------------------------------------------
    # Markdown File Mapping
    # -----------------------------------------------------------------------

    async def _map_markdown_file(
        self,
        file_path: str,
        chunks: list[dict],
        metadata: dict,
    ) -> tuple[list[dict], list[dict]]:
        """Map a Markdown file to KAG entities."""
        knowledge_units = []
        relations = []

        # Create Document entity
        doc_unit = {
            "id": f"doc:{file_path}",
            "type": "document",
            "name": Path(file_path).name,
            "format": "markdown",
            "source_path": file_path,
            "metadata": {"size": metadata.get("size", 0)},
        }
        knowledge_units.append(doc_unit)

        # Process chunks as sections
        for i, chunk in enumerate(chunks):
            section_unit = {
                "id": f"section:{file_path}:{i}",
                "type": "section",
                "name": chunk.get("section_title", f"Section {i}"),
                "document_id": f"doc:{file_path}",
                "level": 1,  # Simplified
                "order": i,
                "source_path": file_path,
                "metadata": {},
            }
            knowledge_units.append(section_unit)

            # Relation: Document HAS_SECTION Section
            relations.append({
                "subject": f"doc:{file_path}",
                "predicate": "HAS_SECTION",
                "object": f"section:{file_path}:{i}",
            })

        return knowledge_units, relations

    # -----------------------------------------------------------------------
    # YAML File Mapping
    # -----------------------------------------------------------------------

    async def _map_yaml_file(
        self,
        file_path: str,
        chunks: list[dict],
        metadata: dict,
    ) -> tuple[list[dict], list[dict]]:
        """Map a YAML file (docker-compose, etc.) to KAG entities."""
        knowledge_units = []
        relations = []

        # Detect docker-compose.yml
        if "docker-compose" in file_path.lower():
            # Create DockerService entities
            # This is simplified - real implementation would parse YAML
            pass

        return knowledge_units, relations

    # -----------------------------------------------------------------------
    # TOML File Mapping (pyproject.toml)
    # -----------------------------------------------------------------------

    async def _map_toml_file(
        self,
        file_path: str,
        chunks: list[dict],
        metadata: dict,
    ) -> tuple[list[dict], list[dict]]:
        """Map a TOML file to KAG entities (extract dependencies)."""
        knowledge_units = []
        relations = []

        # Simplified - would parse TOML properly
        # Extract package dependencies

        return knowledge_units, relations

    # -----------------------------------------------------------------------
    # LaTeX File Mapping
    # -----------------------------------------------------------------------

    async def _map_latex_file(
        self,
        file_path: str,
        chunks: list[dict],
        metadata: dict,
    ) -> tuple[list[dict], list[dict]]:
        """Map a LaTeX file to KAG entities."""
        knowledge_units = []
        relations = []

        # Create Document entity
        doc_unit = {
            "id": f"doc:{file_path}",
            "type": "document",
            "name": Path(file_path).name,
            "format": "latex",
            "source_path": file_path,
            "metadata": metadata,
        }
        knowledge_units.append(doc_unit)

        return knowledge_units, relations

    # -----------------------------------------------------------------------
    # JSON File Mapping
    # -----------------------------------------------------------------------

    async def _map_json_file(
        self,
        file_path: str,
        chunks: list[dict],
        metadata: dict,
    ) -> tuple[list[dict], list[dict]]:
        """Map a JSON file to KAG entities."""
        knowledge_units = []
        relations = []
        # TODO: Implement JSON-specific mapping
        return knowledge_units, relations

    # -----------------------------------------------------------------------
    # Generic File Mapping
    # -----------------------------------------------------------------------

    async def _map_generic_file(
        self,
        file_path: str,
        chunks: list[dict],
        metadata: dict,
    ) -> tuple[list[dict], list[dict]]:
        """Generic mapping for unknown file types."""
        knowledge_units = []
        relations = []

        # Just create chunk entities
        for i, chunk in enumerate(chunks):
            chunk_unit = {
                "id": f"chunk:{chunk.get('hash', f'{file_path}_{i}')}",
                "type": "chunk",
                "name": f"chunk_{Path(file_path).name}_{i}",
                "text": chunk.get("text", ""),
                "source_path": file_path,
                "start_line": chunk.get("start_line", 0),
                "end_line": chunk.get("end_line", 0),
                "hash": chunk.get("hash", ""),
                "metadata": metadata,
            }
            knowledge_units.append(chunk_unit)

        return knowledge_units, relations

    # -----------------------------------------------------------------------
    # Helper Methods
    # -----------------------------------------------------------------------

    def _create_file_entity(
        self,
        file_path: str,
        chunks: list[dict],
        metadata: dict,
    ) -> dict[str, Any] | None:
        """Create a File KnowledgeUnit."""
        if not file_path:
            return None

        path_obj = Path(file_path)
        return {
            "id": f"file:{file_path}",
            "type": "file",
            "name": path_obj.name,
            "path": file_path,
            "language": self._guess_language(file_path),
            "extension": path_obj.suffix,
            "size": metadata.get("size", 0),
            "sha256": metadata.get("sha256", ""),
            "source_path": file_path,
            "metadata": metadata,
        }

    def _guess_language(self, file_path: str) -> str:
        """Guess programming language from file extension."""
        ext = Path(file_path).suffix.lower()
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

    def _guess_service_name(self, file_path: str) -> str:
        """Guess which service a file belongs to."""
        if "gateway" in file_path.lower():
            return "gateway"
        elif "estimation" in file_path.lower():
            return "estimation-service"
        elif "knowledge" in file_path.lower():
            return "knowledge-service"
        else:
            return "unknown"


# Factory function
def get_schema_mapper() -> SchemaMapper:
    """Get a SchemaMapper instance."""
    return SchemaMapper()
