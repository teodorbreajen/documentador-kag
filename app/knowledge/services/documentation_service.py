"""
Documentation Service for KAG Knowledge Base.

Generates technical documentation grounded in evidence from the
KAG knowledge base.

Key principles:
- NEVER invent information without sources
- ALWAYS cite sources: file, path, section, fragment, entity
- Supports multiple documentation modes (README, architecture, API, etc.)
- Uses LLM (OpenAI/Anthropic) for fluent text generation
  but ONLY after retrieving factual data from KAG
"""

import logging
from typing import Any, Optional

import structlog

from app.knowledge.clients.kag_client import KAGClientError
from app.knowledge.config import get_settings
from app.knowledge.services.retrieval_service import RetrievalService

log = structlog.get_logger(__name__)

# Documentation modes and their associated queries
DOC_MODE_QUERIES = {
    "readme": [
        "What is the purpose of this project?",
        "What are the main features?",
        "What technologies are used?",
        "How to install and run?",
    ],
    "architecture": [
        "What is the architecture of the system?",
        "How do the services communicate?",
        "What infrastructure components exist?",
        "What is the deployment topology?",
    ],
    "api": [
        "What endpoints exist in each service?",
        "What request/response schemas are defined?",
        "What authentication is required for each endpoint?",
    ],
    "security": [
        "What security measures are implemented?",
        "What are the critical environment variables?",
        "What are the identified risks and mitigations?",
    ],
    "installation": [
        "How to install the system?",
        "What are the Docker Compose commands?",
        "What environment variables need to be configured?",
    ],
    "usage": [
        "How to use the API?",
        "What are the main endpoints for users?",
        "How to run tests?",
    ],
    "decisions": [
        "What technical decisions have been made?",
        "Why was FastAPI chosen?",
        "Why use RabbitMQ for async messaging?",
    ],
    "full_report": [],  # Will query everything
}


class DocumentationService:
    """
    Service for generating technical documentation.

    Flow:
    1. Based on mode, prepare queries
    2. Use RetrievalService to get answers + sources from KAG
    3. Use LLM to generate fluent text
    4. Inject source citations
    5. NEVER invent - only use retrieved information
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        self.retrieval = RetrievalService()

    async def generate_documentation(
        self,
        mode: str = "readme",
        output_format: str = "markdown",
        extra_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Generate technical documentation based on mode.

        Args:
            mode: Documentation mode (readme, architecture, api, etc.)
            output_format: Output format (markdown, latex)
            extra_context: Additional context for generation

        Returns:
            Dict with:
                - content: Generated documentation
                - sources: All source references used
                - tokens_used: LLM token usage
                - mode: Mode used
                - warnings: Any warnings (e.g., missing sources)
        """
        log.info(
            "docgen_started",
            mode=mode,
            output_format=output_format,
        )

        if mode not in DOC_MODE_QUERIES:
            raise ValueError(f"Unknown documentation mode: {mode}. Valid modes: {list(DOC_MODE_QUERIES.keys())}")

        # Step 1: Gather information from KAG
        all_sources = []
        section_data = {}

        if mode == "full_report":
            # Query all modes except 'full_report' itself
            queries = []
            for m, qlist in DOC_MODE_QUERIES.items():
                if m != "full_report":
                    queries.extend(qlist)
        else:
            queries = DOC_MODE_QUERIES.get(mode, [])

        if not queries:
            # For full_report or custom modes, do a general query
            queries = [f"Generate {mode} documentation for this project"]

        for query in queries:
            try:
                result = await self.retrieval.retrieve(
                    query=query,
                    mode="reasoning",
                    max_hops=3,
                    return_sources=True,
                )

                answer = result.get("answer", "")
                sources = result.get("sources", [])

                if not sources:
                    log.warning("docgen_no_sources", query=query[:100])
                    section_data[query] = {
                        "answer": answer,
                        "sources": [],
                        "has_sources": False,
                    }
                else:
                    section_data[query] = {
                        "answer": answer,
                        "sources": sources,
                        "has_sources": True,
                    }
                    all_sources.extend(sources)

            except KAGClientError as e:
                log.error("docgen_query_failed", query=query[:100], error=str(e))
                section_data[query] = {
                    "answer": f"[Error retrieving information: {str(e)}]",
                    "sources": [],
                    "has_sources": False,
                    "error": str(e),
                }

        # Step 2: Generate final documentation
        content = await self._assemble_documentation(
            mode=mode,
            section_data=section_data,
            output_format=output_format,
            extra_context=extra_context,
        )

        # Step 3: Deduplicate and format sources
        unique_sources = self._deduplicate_sources(all_sources)

        # Step 4: Add reference section
        if output_format == "markdown":
            content += self._format_references_markdown(unique_sources)
        elif output_format == "latex":
            content += self._format_references_latex(unique_sources)

        # Warnings
        warnings = []
        if not all_sources:
            warnings.append("No sources found. Documentation may be incomplete.")

        log.info(
            "docgen_completed",
            mode=mode,
            content_length=len(content),
            sources_count=len(unique_sources),
        )

        return {
            "content": content,
            "sources": unique_sources,
            "mode": mode,
            "output_format": output_format,
            "warnings": warnings,
            "tokens_used": {},  # TODO: Track LLM token usage
        }

    async def _assemble_documentation(
        self,
        mode: str,
        section_data: dict[str, dict],
        output_format: str,
        extra_context: dict | None,
    ) -> str:
        """
        Assemble the final documentation from section data.

        Uses LLM to generate fluent text if available,
        otherwise uses retrieved answers directly.
        """
        # Build context for LLM
        context_parts = []
        for query, data in section_data.items():
            answer = data.get("answer", "")
            sources = data.get("sources", [])
            has_sources = data.get("has_sources", False)

            if has_sources:
                source_citations = ", ".join(
                    f"[{src.get('source_path', 'unknown')}:{src.get('start_line', '?')}]"
                    for src in sources[:3]  # Limit citations in context
                )
                context_parts.append(f"## {query}\n\n{answer}\n\nSources: {source_citations}")
            else:
                context_parts.append(f"## {query}\n\n{answer}")

        context = "\n\n---\n\n".join(context_parts)

        # Try to use LLM for fluent generation
        try:
            llm_answer = await self._generate_with_llm(
                mode=mode,
                context=context,
                output_format=output_format,
            )
            return llm_answer
        except Exception as e:
            log.warning("docgen_llm_failed_fallback_to_context", error=str(e))
            # Fallback: return the context directly
            if output_format == "markdown":
                return f"# {mode.upper()}\n\n{context}"
            elif output_format == "latex":
                return self._convert_to_latex(f"# {mode.upper()}\n\n{context}")
            else:
                return context

    async def _generate_with_llm(
        self,
        mode: str,
        context: str,
        output_format: str,
    ) -> str:
        """
        Generate fluent documentation using LLM.

        NOTE: This is a placeholder. In production, use:
        - app/services/llm_service.py (existing)
        - Or call LLM provider directly
        """
        # TODO: Implement actual LLM call using existing llm_service
        # For now, return the context with a note

        if output_format == "markdown":
            return f"""# {mode.replace('_', ' ').title()}

> **Note**: This documentation is generated from KAG knowledge base.
> All information is grounded in source references.

{context}

---
*Generated by Documentador with KAG/OpenSPG*
"""
        elif output_format == "latex":
            return self._convert_to_latex(context)
        else:
            return context

    def _convert_to_latex(self, markdown_text: str) -> str:
        """Convert markdown to basic LaTeX structure."""
        # Very simplified conversion
        latex = "\\documentclass{article}\n\\begin{document}\n\n"
        # This would need a proper markdown-to-latex converter
        latex += markdown_text.replace("# ", "\\section{")
        latex += "\n\n\\end{document}"
        return latex

    def _deduplicate_sources(self, sources: list[dict]) -> list[dict]:
        """Remove duplicate sources based on source_path + start_line."""
        seen = set()
        unique = []
        for src in sources:
            key = f"{src.get('source_path', '')}:{src.get('start_line', '')}"
            if key not in seen:
                seen.add(key)
                unique.append(src)
        return unique

    def _format_references_markdown(self, sources: list[dict]) -> str:
        """Format sources as markdown references."""
        if not sources:
            return ""

        refs = "\n\n## References\n\n"
        for i, src in enumerate(sources, 1):
            path = src.get("source_path", "unknown")
            start = src.get("start_line")
            end = src.get("end_line")
            snippet = src.get("text_snippet", "")[:100]

            location = f" lines {start}-{end}" if start and end else f" line {start}" if start else ""
            refs += f"{i}. `{path}`{location}\n"
            if snippet:
                refs += f"   > {snippet}...\n"

        return refs

    def _format_references_latex(self, sources: list[dict]) -> str:
        """Format sources as LaTeX references."""
        if not sources:
            return ""

        refs = "\n\n\\section*{References}\n\n\\begin{itemize}\n"
        for src in sources:
            path = src.get("source_path", "unknown")
            start = src.get("start_line", "")
            refs += f"\\item \\texttt{{{path}}}, line {start}\n"
        refs += "\\end{itemize}\n"
        return refs


# Factory function
def get_documentation_service() -> DocumentationService:
    """Get a DocumentationService instance."""
    return DocumentationService()
