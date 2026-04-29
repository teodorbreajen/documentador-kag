# KAG_IMPLEMENTATION_GUIDE.md — Guía de Implementación KAG

> **Fecha:** 2026-04-28  
> **Arquitecto:** Arquitecto Senior de IA  
> **Propósito:** Guía paso a paso para implementar KAG/OpenSPG en documentador

---

## 1. Introducción

Esta guía describe cómo integrar **KAG (Knowledge Augmented Generation)** usando **OpenSPG** en el proyecto documentador, transformándolo de un sistema de estimaciones a una plataforma de documentación técnica fundamentada en conocimiento estructurado.

### Lo que se ha añadido:
- Módulo `app/knowledge/` completo y aislado
- Cliente HTTP para KAG (`kag_client.py`)
- Servicios de ingesta, indexación, recuperación y generación documental
- Endpoints FastAPI en `/api/v1/kag/*`
- Configuración en `.env.example` y `app/knowledge/config.py`
- Docker Compose separado para OpenSPG/KAG
- Métricas Prometheus y logs estructurados
- Tests con pytest

---

## 2. Cómo Arrancar KAG/OpenSPG

### 2.1 Prerrequisitos

```bash
# Docker y Docker Compose instalados
docker --version
docker compose version

# Verificar que el stack principal esté ejecutándose
docker compose ps
# Debe mostrar: api-gateway, estimation-service, redis, rabbitmq, minio
```

### 2.2 Levantar KAG/OpenSPG

```bash
# Opción A: Compose separado (RECOMENDADO)
docker compose -f docker-compose.kag.yml up -d

# Verificar que los servicios están saludables
docker compose -f docker-compose.kag.yml ps

# Debe mostrar:
# - kag-server (puerto 8887)
# - kag-mysql (puerto 13306)
# - kag-neo4j (puertos 17474, 17687)
```

### 2.3 Verificar KAG

```bash
# Health check de KAG
curl http://localhost:8887/health

# Si responde, KAG está listo
# Respuesta esperada: {"status": "healthy", ...}
```

---

## 3. Cómo Configurar `.env`

### 3.1 Copiar y Ajustar Variables

```bash
cp .env.example .env
```

Editar `.env` y configurar:

```bash
# ----------------------------------------------------------------
# KAG / OpenSPG Integration
# ----------------------------------------------------------------
KAG_ENABLED=true
KAG_MODE=http
KAG_BASE_URL=http://kag-server:8887    # Para contenedores Docker
KAG_PUBLIC_URL=http://localhost:8887   # Para acceso desde host
KAG_USERNAME=openspg
KAG_PASSWORD=openspg@kag               # ¡CAMBIAR EN PRODUCCIÓN!
KAG_PROJECT_NAME=documentador
KAG_KNOWLEDGE_BASE_NAME=documentador-kb
KAG_TIMEOUT_SECONDS=60
KAG_RETRY_ATTEMPTS=3
KAG_RETRY_BACKOFF_SECONDS=2
KAG_USE_MCP=false
KAG_HTTP_API_DISCOVERY=true
KAG_FALLBACK_TO_LLM_CONTEXT=true

# ----------------------------------------------------------------
# Documentación Knowledge Ingestion
# ----------------------------------------------------------------
DOC_INGESTION_ENABLED=true
DOC_SOURCE_ROOT=.
DOC_ALLOWED_EXTENSIONS=.py,.md,.txt,.yml,.yaml,.toml,.json,.tex,.pdf,.doc,.docx,.html,.css,.js,.ts,.tsx
DOC_EXCLUDED_DIRS=.git,.venv,venv,__pycache__,node_modules,.mypy_cache,.pytest_cache,tests
DOC_CHUNK_MAX_CHARS=2500
DOC_CHUNK_OVERLAP_CHARS=250
DOC_STORE_ORIGINALS_IN_MINIO=true
DOC_MINIO_PREFIX=kag-sources/
DOC_INDEX_ON_STARTUP=false
```

**⚠️ IMPORTANTE:** Cambiar `KAG_PASSWORD` y otras credenciales en producción.

---

## 4. Cómo Indexar Documentos

### 4.1 Indexación Manual (vía API)

```bash
# Ingesta documentos desde DOC_SOURCE_ROOT
curl -X POST http://localhost:8000/api/v1/kag/ingest \
  -H "Content-Type: application/json" \
  -d '{"source_root": ".", "force_reindex": false}'

# Respuesta:
# {"status": "queued", "files_processed": 10, "chunks_created": 150, ...}
```

### 4.2 Reindexación Completa

```bash
curl -X POST http://localhost:8000/api/v1/kag/reindex \
  -H "Content-Type: application/json" \
  -d '{"force": true}'
```

### 4.3 Verificar Estado del Job

```bash
# Obtener ID del job desde la respuesta de ingesta
curl http://localhost:8000/api/v1/kag/jobs/{job_id}
```

---

## 5. Cómo Consultar

### 5.1 Consulta con Razonamiento

```bash
curl -X POST http://localhost:8000/api/v1/kag/query \
  -H "Content-Type: application/json" \
  -d '{
    "query": "¿Qué endpoints expone el gateway?",
    "mode": "reasoning",
    "max_hops": 3,
    "return_sources": true
  }'
```

**Respuesta:**
```json
{
  "answer": "El gateway expone los siguientes endpoints...",
  "sources": [
    {
      "source_path": "app/gateway/main.py",
      "start_line": 139,
      "end_line": 168,
      "entity_id": "endpoint:create_estimation"
    }
  ],
  "entities": [...],
  "relations": [...]
}
```

### 5.2 Pregunta Simple

```bash
curl -X POST http://localhost:8000/api/v1/kag/query \
  -H "Content-Type: application/json" \
  -d '{"query": "¿Qué tecnologías usa el proyecto?", "mode": "simple"}'
```

---

## 6. Cómo Generar Documentación

### 6.1 Modos Disponibles

| Modo | Descripción |
|------|-------------|
| `readme` | Genera README técnico basado en el proyecto |
| `architecture` | Documentación de arquitectura de microservicios |
| `api` | Documentación de endpoints y esquemas |
| `security` | Medidas de seguridad implementadas |
| `installation` | Guía de instalación y despliegue |
| `usage` | Guía de uso de la API |
| `decisions` | Decisiones técnicas tomadas |
| `full_report` | Informe completo que combina todos los modos |

### 6.2 Ejemplo: Generar Documentación de Arquitectura

```bash
curl -X POST http://localhost:8000/api/v1/kag/generate-doc \
  -H "Content-Type: application/json" \
  -d '{
    "mode": "architecture",
    "output_format": "markdown"
  }'
```

**Respuesta incluye:**
- Contenido generado (Markdown o LaTeX)
- Fuentes utilizadas (con paths, líneas, fragmentos)
- Advertencias si no hay suficientes fuentes
- Tokens utilizados

### 6.3 Ejemplo de Salida

```markdown
# ARCHITECTURE

> **Note**: This documentation is generated from KAG knowledge base.
> All information is grounded in source references.

## What is the architecture of the system?

The system uses a microservices architecture with two main services...
[Fuente: app/gateway/main.py:75-82]

## How do the services communicate?

The gateway communicates with estimation-service via HTTP...
[Fuente: app/gateway/clients/estimation_client.py:28-34]

---
## References

1. `app/gateway/main.py`, line 75
   > The application uses FastAPI for the gateway...

2. `app/gateway/clients/estimation_client.py`, line 28
   > The client uses httpx for HTTP requests...
```

---

## 7. Cómo Ejecutar Tests

### 7.1 Tests de KAG

```bash
# Ejecutar todos los tests de knowledge
pytest tests/knowledge/ -v

# Tests específicos
pytest tests/knowledge/test_kag_client.py -v
pytest tests/knowledge/test_ingestion_service.py -v
pytest tests/knowledge/test_retrieval_service.py -v
pytest tests/knowledge/test_documentation_service.py -v
pytest tests/knowledge/test_knowledge_router.py -v
```

### 7.2 Cobertura

```bash
# Con cobertura
pytest tests/knowledge/ --cov=app.knowledge --cov-report=term-missing
```

---

## 8. Cómo Depurar Errores Frecuentes

### 8.1 KAG no disponible

**Síntoma:** `KAG unavailable` en respuestas.

**Solución:**
```bash
# Verificar que KAG esté corriendo
docker compose -f docker-compose.kag.yml ps

# Ver logs
docker compose -f docker-compose.kag.yml logs kag-server

# Verificar conexión desde documentador
docker exec api-gateway curl http://kag-server:8887/health
```

### 8.2 Error de Indexación

**Síntoma:** "indexing failed" en logs.

**Solución:**
```bash
# Verificar RabbitMQ (si se usa para indexación asíncrona)
docker exec rabbitmq rabbitmqctl list_queues

# Verificar Redis
docker exec redis redis-cli PING
```

### 8.3 No se encuentran fuentes

**Síntoma:** Respuestas sin `sources: []`.

**Solución:**
1. Verificar que la indexación se haya completado
2. Verificar `DOC_SOURCE_ROOT` y extensiones permitidas
3. Revisar logs de ingesta: buscar "ingestion_file_processed"

---

## 9. Pasar de Local a Servidor

### 9.1 Preparación

```bash
# 1. Cambiar todas las credenciales en .env
# 2. Comentar puertos expuestos en docker-compose.kag.yml
# 3. Configurar HTTPS en gateway (via proxy inverso)

# Editar docker-compose.kag.yml:
# kag-server:
#   ports:
#     - "8887:8887"  # COMENTAR EN PRODUCCIÓN
```

### 9.2 Despliegue

```bash
# Levantar stack completo
docker compose up -d
docker compose -f docker-compose.kag.yml up -d

# Verificar servicios
docker compose ps
docker compose -f docker-compose.kag.yml ps
```

### 9.3 Monitoreo

```bash
# Métricas Prometheus
curl http://localhost:8000/metrics | grep kag_

# Ejemplos:
# kag_health_status 1
# kag_ingestion_jobs_total{status="success"} 5
# kag_query_total{mode="reasoning"} 10
```

---

## 10. Estructura de Archivos Creados

```
app/
├── knowledge/                      # NUEVO MÓDULO
│   ├── __init__.py
│   ├── config.py                   # Settings para KAG
│   ├── schemas.py                  # (opcional) Pydantic schemas
│   ├── clients/
│   │   ├── __init__.py
│   │   └── kag_client.py          # Cliente HTTP para KAG
│   ├── services/
│   │   ├── __init__.py
│   │   ├── ingestion_service.py    # Lógica de ingesta
│   │   ├── indexing_service.py     # Mapeo y envío a KAG
│   │   ├── retrieval_service.py    # Consultas a KAG
│   │   ├── documentation_service.py # Generación de documentación
│   │   ├── source_resolver.py     # Resolución de fuentes
│   │   └── schema_mapper.py       # Mapeo a esquema KAG
│   ├── routers/
│   │   ├── __init__.py
│   │   └── knowledge.py           # Endpoints FastAPI
│   └── workers/
│       ├── __init__.py
│       └── indexing_worker.py      # (futuro) Consumidor RabbitMQ
│
docs/
├── KAG_AUDIT.md                 # Auditoría inicial
├── KAG_OPENSPG_RESEARCH.md      # (pendiente) Investigación técnica
├── KAG_ARCHITECTURE.md          # Arquitectura
├── KAG_SCHEMA.md               # Modelo de conocimiento
├── KAG_SECURITY.md            # Seguridad
├── KAG_IMPLEMENTATION_GUIDE.md # (este archivo)
├── KAG_OPERATIONS.md           # (pendiente) Operaciones
└── KAG_ROADMAP.md             # (pendiente) Roadmap

docker-compose.kag.yml            # (NUEVO) Compose para KAG
.env.example                     # (ACTUALIZADO) Variables KAG
```

---

## 11. Resumen de Comandos Clave

```bash
# Arrancar KAG
docker compose -f docker-compose.kag.yml up -d

# Indexar documentos
curl -X POST http://localhost:8000/api/v1/kag/ingest

# Consultar
curl -X POST http://localhost:8000/api/v1/kag/query -d '{"query": "..."}'

# Generar documentación
curl -X POST http://localhost:8000/api/v1/kag/generate-doc -d '{"mode": "readme"}'

# Tests
pytest tests/knowledge/ -v

# Verificar sintaxis
ruff check app/knowledge/

# Verificar Docker Compose
docker compose config
docker compose -f docker-compose.kag.yml config
```

---

> "La implementación no es el final, es el comienzo de un sistema que crece con conocimiento." — Arquitecto Senior
