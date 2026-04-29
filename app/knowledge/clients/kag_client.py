"""
KAG Client - Cliente HTTP para KAG/OpenSPG.

Este módulo proporciona una interfaz Python para interactuar con
KAG (Knowledge Augmented Generation) via HTTP API.

IMPORTANTE: 
- Los endpoints se descubren automáticamente si KAG_HTTP_API_DISCOVERY=true
- Si la API real difiere de lo esperado, se documenta en KAG_API_MAPPING.md
- No se inventan endpoints. Se adapta a la API real.
"""

import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx

from app.knowledge.config import get_settings

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Excepciones
# ---------------------------------------------------------------------------


class KAGClientError(Exception):
    """Raised when KAG client cannot complete the operation."""

    def __init__(self, message: str, status_code: int | None = None, response_text: str | None = None) -> None:
        self.message = message
        self.status_code = status_code
        self.response_text = response_text
        super().__init__(message)


class KAGDiscoveryError(KAGClientError):
    """Raised when API discovery fails."""


class KAGTimeoutError(KAGClientError):
    """Raised when request to KAG times out."""


# ---------------------------------------------------------------------------
# Configuración de Timeouts
# ---------------------------------------------------------------------------


def _get_timeout() -> httpx.Timeout:
    """Create timeout configuration from settings."""
    settings = get_settings()
    return httpx.Timeout(
        connect=settings.KAG_TIMEOUT_SECONDS,
        read=settings.KAG_TIMEOUT_SECONDS,
        write=settings.KAG_TIMEOUT_SECONDS,
        pool=settings.KAG_TIMEOUT_SECONDS,
    )


# ---------------------------------------------------------------------------
# Descubrimiento de API (Discovery)
# ---------------------------------------------------------------------------


@dataclass
class KAGEndpoints:
    """Discovered or configured KAG API endpoints."""

    base_url: str
    health: str = "/health"
    create_kb: str = "/api/v1/knowledge_base"
    index_document: str = "/api/v1/index"
    query: str = "/api/v1/query"
    ask: str = "/api/v1/ask"
    reason: str = "/api/v1/reason"
    sources: str = "/api/v1/sources"
    openapi: str = "/openapi.json"

    def to_dict(self) -> dict[str, str]:
        """Return endpoints as dictionary."""
        return {
            "base_url": self.base_url,
            "health": self.health,
            "create_kb": self.create_kb,
            "index_document": self.index_document,
            "query": self.query,
            "ask": self.ask,
            "reason": self.reason,
            "sources": self.sources,
            "openapi": self.openapi,
        }


class KAGAPIDiscovery:
    """
    Discovers KAG API endpoints by:
    1. Checking /openapi.json or /swagger.json
    2. Checking /docs and parsing links
    3. Falling back to common endpoint patterns
    """

    COMMON_ENDPOINTS = {
        "health": ["/health", "/api/v1/health", "/actuator/health"],
        "create_kb": ["/api/v1/knowledge_base", "/api/knowledge_base", "/kb"],
        "index_document": ["/api/v1/index", "/api/index", "/index"],
        "query": ["/api/v1/query", "/api/query", "/query"],
        "ask": ["/api/v1/ask", "/api/ask", "/ask"],
        "reason": ["/api/v1/reason", "/api/reason", "/reason"],
        "sources": ["/api/v1/sources", "/api/sources", "/sources"],
    }

    def __init__(self, base_url: str, timeout: float = 5.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._discovered: dict[str, str] = {}

    async def discover(self) -> KAGEndpoints:
        """
        Attempt to discover API endpoints.

        Strategy:
        1. Try OpenAPI/Swagger spec
        2. Try common endpoint patterns
        3. Return best guess
        """
        endpoints = KAGEndpoints(base_url=self.base_url)

        # Try OpenAPI discovery
        openapi_paths = await self._try_openapi()
        if openapi_paths:
            log.info("kag_api_discovery_openapi_success", paths=openapi_paths)
            self._update_from_openapi(endpoints, openapi_paths)
            return endpoints

        # Fallback: try common patterns
        log.warning("kag_api_discovery_fallback_to_common_patterns")
        await self._try_common_patterns(endpoints)

        return endpoints

    async def _try_openapi(self) -> dict[str, Any]:
        """Try to fetch OpenAPI/Swagger specification."""
        for spec_path in ["/openapi.json", "/swagger.json", "/api/openapi.json", "/v2/api-docs"]:
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.get(f"{self.base_url}{spec_path}")
                    if response.status_code == 200:
                        spec = response.json()
                        paths = spec.get("paths", {})
                        log.info("kag_openapi_found", spec_path=spec_path, paths=list(paths.keys()))
                        return paths
            except Exception as e:
                log.debug("kag_openapi_try_failed", spec_path=spec_path, error=str(e))
                continue
        return {}

    def _update_from_openapi(self, endpoints: KAGEndpoints, paths: dict) -> None:
        """Update endpoints from OpenAPI paths."""
        path_keys = list(paths.keys())

        # Health
        for p in path_keys:
            if "health" in p.lower():
                endpoints.health = p

        # Knowledge base creation
        for p in path_keys:
            if "knowledge_base" in p or "kb" in p:
                endpoints.create_kb = p

        # Index
        for p in path_keys:
            if "index" in p.lower():
                endpoints.index_document = p

        # Query
        for p in path_keys:
            if p.lower() == "/query" or "query" in p.lower():
                endpoints.query = p

        # Ask
        for p in path_keys:
            if p.lower() == "/ask" or "ask" in p.lower():
                endpoints.ask = p

        # Reason
        for p in path_keys:
            if "reason" in p.lower():
                endpoints.reason = p

        # Sources
        for p in path_keys:
            if "source" in p.lower():
                endpoints.sources = p

    async def _try_common_patterns(self, endpoints: KAGEndpoints) -> None:
        """Try common endpoint patterns with HEAD/GET requests."""
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for endpoint_name, path_list in self.COMMON_ENDPOINTS.items():
                for path in path_list:
                    try:
                        response = await client.head(f"{self.base_url}{path}")
                        if response.status_code in [200, 204, 405]:  # 405 = Method not allowed (but endpoint exists)
                            setattr(endpoints, endpoint_name, path)
                            log.info("kag_endpoint_discovered", endpoint=endpoint_name, path=path)
                            break
                    except Exception as e:
                        log.debug("kag_endpoint_try_failed", endpoint=endpoint_name, path=path, error=str(e))
                        continue


# ---------------------------------------------------------------------------
# KAG Client
# ---------------------------------------------------------------------------


class KAGClient:
    """
    Client for KAG/OpenSPG HTTP API.

    Usage:
        client = KAGClient()
        await client.health_check()
        await client.create_or_update_knowledge_base(...)
    """

    def __init__(self, discover: bool = False) -> None:
        self.settings = get_settings()
        self.base_url = self.settings.KAG_BASE_URL.rstrip("/")
        self.timeout = _get_timeout()
        self.endpoints: KAGEndpoints | None = None
        self._discover_on_init = discover or self.settings.KAG_HTTP_API_DISCOVERY

    async def _ensure_endpoints(self) -> KAGEndpoints:
        """Ensure endpoints are discovered/loaded."""
        if self.endpoints is not None:
            return self.endpoints

        if self._discover_on_init:
            discovery = KAGAPIDiscovery(self.base_url)
            self.endpoints = await discovery.discover()
            # Log the discovered endpoints for debugging
            log.info("kag_endpoints_discovered", **self.endpoints.to_dict())
        else:
            # Use default/common endpoints
            self.endpoints = KAGEndpoints(base_url=self.base_url)
            log.info("kag_endpoints_default", **self.endpoints.to_dict())

        return self.endpoints

    def _get_auth_headers(self) -> dict[str, str]:
        """Get authentication headers if configured."""
        headers = {}
        if self.settings.KAG_USERNAME and self.settings.KAG_PASSWORD:
            # Basic auth or token - depends on KAG implementation
            # For now, assume basic auth header if needed
            import base64

            credentials = f"{self.settings.KAG_USERNAME}:{self.settings.KAG_PASSWORD}"
            encoded = base64.b64encode(credentials.encode()).decode()
            headers["Authorization"] = f"Basic {encoded}"
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        json_data: dict | None = None,
        retries: int | None = None,
    ) -> dict[str, Any]:
        """
        Make an HTTP request to KAG API with retry logic.

        Args:
            method: HTTP method (GET, POST, etc.)
            path: API path (without base URL)
            json_data: JSON payload for POST/PUT
            retries: Number of retries (defaults to settings.KAG_RETRY_ATTEMPTS)

        Returns:
            Parsed JSON response

        Raises:
            KAGClientError: If request fails after retries
            KAGTimeoutError: If request times out
        """
        retries = retries if retries is not None else self.settings.KAG_RETRY_ATTEMPTS
        backoff = self.settings.KAG_RETRY_BACKOFF_SECONDS
        url = f"{self.base_url}{path}"

        headers = self._get_auth_headers()
        headers["Content-Type"] = "application/json"

        for attempt in range(retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self.timeout, headers=headers) as client:
                    log.info(
                        "kag_request_start",
                        method=method,
                        url=url,
                        attempt=attempt + 1,
                        max_retries=retries,
                    )

                    if method.upper() == "GET":
                        response = await client.get(url, params=json_data)
                    elif method.upper() == "POST":
                        response = await client.post(url, json=json_data)
                    elif method.upper() == "PUT":
                        response = await client.put(url, json=json_data)
                    elif method.upper() == "DELETE":
                        response = await client.delete(url)
                    else:
                        raise KAGClientError(f"Unsupported HTTP method: {method}")

                    response.raise_for_status()
                    return response.json()

            except httpx.TimeoutException as exc:
                log.warning("kag_request_timeout", attempt=attempt + 1, url=url, error=str(exc))
                if attempt >= retries:
                    raise KAGTimeoutError(f"Request to {url} timed out after {retries} retries") from exc
                await self._sleep(backoff * (attempt + 1))

            except httpx.HTTPStatusError as exc:
                log.warning(
                    "kag_request_http_error",
                    attempt=attempt + 1,
                    url=url,
                    status_code=exc.response.status_code,
                    response_text=exc.response.text[:500],  # Truncate for logging
                )
                if attempt >= retries or exc.response.status_code in [400, 401, 403, 404]:
                    raise KAGClientError(
                        f"KAG API error: {exc.response.status_code}",
                        status_code=exc.response.status_code,
                        response_text=exc.response.text[:500],
                    ) from exc
                await self._sleep(backoff * (attempt + 1))

            except Exception as exc:
                log.warning("kag_request_error", attempt=attempt + 1, url=url, error=str(exc))
                if attempt >= retries:
                    raise KAGClientError(f"Request to {url} failed: {exc}") from exc
                await self._sleep(backoff * (attempt + 1))

        raise KAGClientError(f"Request to {url} failed after {retries} retries")

    @staticmethod
    async def _sleep(seconds: float) -> None:
        """Async sleep for backoff."""
        import asyncio

        await asyncio.sleep(seconds)

    # -----------------------------------------------------------------------
    # Health Check
    # -----------------------------------------------------------------------

    async def health_check(self) -> dict[str, Any]:
        """
        Check KAG service health.

        Returns:
            Health status dict, e.g. {"status": "healthy", ...}

        Raises:
            KAGClientError: If KAG is unreachable
        """
        endpoints = await self._ensure_endpoints()
        try:
            result = await self._request("GET", endpoints.health)
            log.info("kag_health_check_success", status=result.get("status", "unknown"))
            return result
        except KAGClientError as exc:
            log.error("kag_health_check_failed", error=str(exc))
            # Try the default health endpoint if different
            if endpoints.health != "/health":
                try:
                    result = await self._request("GET", "/health")
                    return result
                except KAGClientError:
                    pass
            raise

    # -----------------------------------------------------------------------
    # Knowledge Base Operations
    # -----------------------------------------------------------------------

    async def create_or_update_knowledge_base(
        self,
        name: str | None = None,
        description: str = "Knowledge base for documentador",
    ) -> dict[str, Any]:
        """
        Create or update a knowledge base in KAG.

        Args:
            name: Knowledge base name (defaults to KAG_KNOWLEDGE_BASE_NAME)
            description: Description of the knowledge base

        Returns:
            KAG response with KB details
        """
        endpoints = await self._ensure_endpoints()
        kb_name = name or self.settings.KAG_KNOWLEDGE_BASE_NAME

        payload = {
            "name": kb_name,
            "description": description,
            "project": self.settings.KAG_PROJECT_NAME,
        }

        try:
            result = await self._request("POST", endpoints.create_kb, json_data=payload)
            log.info("kag_kb_created", kb_name=kb_name, response=result)
            return result
        except KAGClientError as exc:
            # Try PUT for update if POST fails
            if "already exists" in str(exc).lower() or (exc.status_code and exc.status_code == 409):
                log.info("kag_kb_exists_trying_update", kb_name=kb_name)
                result = await self._request("PUT", f"{endpoints.create_kb}/{kb_name}", json_data=payload)
                return result
            raise

    # -----------------------------------------------------------------------
    # Indexing Operations
    # -----------------------------------------------------------------------

    async def index_document(
        self,
        knowledge_base: str | None = None,
        knowledge_units: list[dict] | None = None,
        chunks: list[dict] | None = None,
        relations: list[dict] | None = None,
    ) -> dict[str, Any]:
        """
        Index documents/chunks into KAG knowledge base.

        Args:
            knowledge_base: KB name (defaults to KAG_KNOWLEDGE_BASE_NAME)
            knowledge_units: List of KnowledgeUnit dicts
            chunks: List of Chunk dicts
            relations: List of Relation dicts

        Returns:
            KAG indexing response
        """
        endpoints = await self._ensure_endpoints()
        kb_name = knowledge_base or self.settings.KAG_KNOWLEDGE_BASE_NAME

        payload = {
            "knowledge_base": kb_name,
            "knowledge_units": knowledge_units or [],
            "chunks": chunks or [],
            "relations": relations or [],
        }

        result = await self._request("POST", endpoints.index_document, json_data=payload)
        log.info("kag_document_indexed", kb_name=kb_name, chunks_count=len(chunks or []))
        return result

    # -----------------------------------------------------------------------
    # Query Operations
    # -----------------------------------------------------------------------

    async def query(
        self,
        query: str,
        knowledge_base: str | None = None,
        mode: str = "reasoning",
        max_hops: int = 3,
        return_sources: bool = True,
    ) -> dict[str, Any]:
        """
        Query the KAG knowledge base.

        Args:
            query: Natural language query
            knowledge_base: KB name (defaults to KAG_KNOWLEDGE_BASE_NAME)
            mode: Query mode ("reasoning", "simple", etc.)
            max_hops: Maximum hops for multi-hop reasoning
            return_sources: Whether to return source references

        Returns:
            Query response with answer, sources, entities, relations
        """
        endpoints = await self._ensure_endpoints()
        kb_name = knowledge_base or self.settings.KAG_KNOWLEDGE_BASE_NAME

        payload = {
            "knowledge_base": kb_name,
            "query": query,
            "mode": mode,
            "max_hops": max_hops,
            "return_sources": return_sources,
        }

        result = await self._request("POST", endpoints.query, json_data=payload)
        log.info("kag_query_success", query=query[:100], mode=mode, sources_count=len(result.get("sources", [])))
        return result

    async def ask(
        self,
        question: str,
        knowledge_base: str | None = None,
        context: dict | None = None,
    ) -> dict[str, Any]:
        """
        Ask a question (simpler interface than query).

        Args:
            question: Question to ask
            knowledge_base: KB name
            context: Additional context

        Returns:
            Answer with sources
        """
        endpoints = await self._ensure_endpoints()
        kb_name = knowledge_base or self.settings.KAG_KNOWLEDGE_BASE_NAME

        payload = {
            "knowledge_base": kb_name,
            "question": question,
            "context": context or {},
        }

        result = await self._request("POST", endpoints.ask, json_data=payload)
        log.info("kag_ask_success", question=question[:100])
        return result

    async def reason(
        self,
        query: str,
        knowledge_base: str | None = None,
        atomic_queries: list[str] | None = None,
    ) -> dict[str, Any]:
        """
        Reason over knowledge graph with multi-hop reasoning.

        Args:
            query: Complex query requiring reasoning
            knowledge_base: KB name
            atomic_queries: Pre-decomposed atomic queries (optional)

        Returns:
            Reasoning result with intermediate steps
        """
        endpoints = await self._ensure_endpoints()
        kb_name = knowledge_base or self.settings.KAG_KNOWLEDGE_BASE_NAME

        payload = {
            "knowledge_base": kb_name,
            "query": query,
            "atomic_queries": atomic_queries or [],
        }

        result = await self._request("POST", endpoints.reason, json_data=payload)
        log.info("kag_reason_success", query=query[:100])
        return result

    # -----------------------------------------------------------------------
    # Source Retrieval
    # -----------------------------------------------------------------------

    async def get_sources(
        self,
        source_ids: list[str] | None = None,
        filters: dict | None = None,
    ) -> dict[str, Any]:
        """
        Retrieve source references from KAG.

        Args:
            source_ids: List of source IDs to retrieve
            filters: Filters to apply (e.g., {"source_path": "app/gateway/main.py"})

        Returns:
            Source references
        """
        endpoints = await self._ensure_endpoints()

        payload: dict[str, Any] = {}
        if source_ids:
            payload["source_ids"] = source_ids
        if filters:
            payload["filters"] = filters

        result = await self._request("POST", endpoints.sources, json_data=payload)
        log.info("kag_sources_retrieved", count=len(result.get("sources", [])))
        return result


# ---------------------------------------------------------------------------
# Factory function
# ---------------------------------------------------------------------------


def get_kag_client(discover: bool = False) -> KAGClient:
    """
    Factory function to get a KAGClient instance.

    Usage:
        client = get_kag_client(discover=True)
        await client.health_check()
    """
    return KAGClient(discover=discover)
