# KAG_ARCHITECTURE.md — Arquitectura KAG para Documentador

> **Fecha:** 2026-04-28  
> **Arquitecto:** Arquitecto Senior de IA  
> **Propósito:** Diseño de arquitectura para integración KAG/OpenSPG en documentador

---

## 1. Visión de Arquitectura

El objetivo es transformar **documentador** de un sistema de estimaciones asistidas por IA a una **plataforma de documentación técnica fundamentada en conocimiento estructurado**, sin romper la funcionalidad existente.

### Principio de Diseño
> **"No sustituyas lo que ya funciona. Integra KAG como una capa adicional."**

---

## 2. Diagrama de Arquitectura (Textual)

```
┌─────────────────────────────────────────────────────────────────────┐
│                         USUARIO / API                            │
└───────────────────────────────┬───────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      API GATEWAY (FastAPI:8000)                  │
│  - Rate Limiting (existente)                                    │
│  - Circuit Breaker (existente)                                  │
│  - CORS (existente)                                            │
│  - Auth interna (x-internal-api-key) (existente)               │
│                                                                 │
│  Endpoints:                                                      │
│  /api/v1/estimate/* (existente - NO TOCAR)                    │
│  /api/v1/kag/* (NUEVO - enrutado a knowledge service)          │
└──────────────┬─────────────────────────────────┬─────────────────┘
               │                                 │
               ▼                                 ▼
┌──────────────────────┐              ┌──────────────────────────────┐
│ estimation-service   │              │   KNOWLEDGE SERVICE          │
│ (FastAPI:8001)     │              │   (NUEVO módulo interno)    │
│ - POST /internal/   │              │                              │
│   v1/estimate      │              │   app/knowledge/             │
│ - LLM estimation   │              │   - routers/knowledge.py     │
│ - Redis/Outbox     │              │   - services/                 │
│   (existente)      │              │     - ingestion_service.py    │
│                    │              │     - indexing_service.py     │
│                    │              │     - retrieval_service.py    │
│                    │              │     - documentation_service.py│
└──────────────────────┘              │   - clients/kag_client.py  │
                                     │   - workers/               │
                                     └────────────┬─────────────────┘
                                                  │
                    ┌─────────────────────────────────┼─────────────────────────────────┐
                    │                                 │                                 │
                    ▼                                 ▼                                 ▼
        ┌──────────────────────┐       ┌──────────────────────┐       ┌──────────────────────┐
        │   KAG / OpenSPG      │       │   MinIO (9000/9001) │       │   RabbitMQ (5672)    │
        │   (Docker Externo)   │       │   (existente)        │       │   (existente)        │
        │   Puerto: 8887        │       │                      │       │                      │
        │                      │       │ - kag-sources/       │       │ - kag-index-queue   │
        │ - kg-builder        │       │   (docs originales)  │       │   (NUEVA cola)      │
        │ - kg-solver         │       │                      │       │                      │
        │ - Knowledge Graph   │       └──────────────────────┘       └──────────────────────┘
        └──────────────────────┘                    │                                 │
                    │                               │                               │
                    ▼                               ▼                               ▼
        ┌──────────────────────┐       ┌──────────────────────┐       ┌──────────────────────┐
        │   Redis (6379)       │       │   Prometheus          │       │   LLM Provider       │
        │   (existente)        │       │   (existente)        │       │   (OpenAI/Anthropic) │
        │                      │       │                      │       │   (existente)        │
        │ - kag:jobs:*        │       │ - kag_* metrics     │       │                      │
        │   (NUEVO)           │       │   (NUEVAS)          │       │                      │
        └──────────────────────┘       └──────────────────────┘       └──────────────────────┘
```

---

## 3. Flujo de Ingesta Documental

```
1. Usuario solicita ingesta
   POST /api/v1/kag/ingest
   
2. Gateway valida request (rate limit, auth opcional)
   ↓
3. Knowledge Service - IngestionService
   ├── Leer DOC_SOURCE_ROOT (configurable)
   ├── Excluir DOC_EXCLUDED_DIRS
   ├── Filtrar por DOC_ALLOWED_EXTENSIONS
   ├── Calcular SHA256 de cada archivo
   ├── Detectar cambios (comparar con hash previo en Redis)
   └── Para cada archivo:
       ├── Leer contenido (texto/código/markdown/json/yaml)
       ├── Para PDF/DOC/DOCX: usar estrategia configurada
       ├── Dividir en chunks (DOC_CHUNK_MAX_CHARS, DOC_CHUNK_OVERLAP_CHARS)
       ├── Preservar metadata:
       │   - source_path
       │   - start_line / end_line
       │   - section_title (si aplica)
       │   - hash del chunk
       └── Subir original a MinIO si DOC_STORE_ORIGINALS_IN_MINIO=true
           ↓
4. Enviar trabajo a RabbitMQ (cola: kag.index.queue)
   ├── Mensaje contiene:
   │   - job_id (UUID)
   │   - file_path
   │   - chunks[]
   │   - metadata
   └── Guardar estado inicial en Redis: kag:jobs:{job_id} = "pending"
   
5. Retornar job_id al usuario
   Response: { "job_id": "xxx", "status": "queued" }
```

---

## 4. Flujo de Indexación (Asíncrono vía RabbitMQ)

```
1. IndexingWorker (consumidor RabbitMQ)
   Consume mensajes de: kag.index.queue
   ↓
2. Cambiar estado en Redis: kag:jobs:{job_id} = "processing"
   ↓
3. IndexingService - Mapear a Esquema KAG
   ├── Para cada chunk:
   │   ├── Crear KnowledgeUnit (entidad de conocimiento)
   │   ├── Establecer relaciones con entidades del proyecto
   │   └── Preparar estructura para kg-builder
   └── Construir grafo de conocimiento:
       ├── Nodos: Project, Module, File, Class, Function, Endpoint, etc.
       └── Aristas: CONTAINS, DEFINES, USES, DEPENDS_ON, etc.
   ↓
4. Enviar a KAG/OpenSPG vía KAGClient (HttpAPI)
   POST http://openspg-server:8887/api/v1/knowledge_base/{kb_name}/index
   ├── Payload: { knowledge_units: [...], chunks: [...], relations: [...] }
   ├── Timeout: KAG_TIMEOUT_SECONDS (60s)
   └── Retry: KAG_RETRY_ATTEMPTS (3) con backoff
   ↓
5. KAG responde con éxito o error
   ├── Éxito:
   │   - Cambiar estado en Redis: kag:jobs:{job_id} = "indexed"
   │   - Almacenar source_references en Redis
   │   - Publicar evento en exchange de completado (opcional)
   └── Error:
       - Cambiar estado en Redis: kag:jobs:{job_id} = "failed"
       - Almacenar error_message
       - Reintentar via RabbitMQ retry exchange (si está configurado)
```

---

## 5. Flujo de Consulta (Query)

```
1. Usuario realiza consulta técnica
   POST /api/v1/kag/query
   Body: { "query": "¿Qué endpoints expone el gateway?" }
   ↓
2. Gateway → Knowledge Service - RetrievalService
   ↓
3. RetrievalService usa KAGClient para consultar KAG
   POST http://openspg-server:8887/api/v1/query
   Body: {
     "knowledge_base": "documentador-kb",
     "query": "¿Qué endpoints expone el gateway?",
     "mode": "reasoning",  // Multi-hop reasoning
     "max_hops": 3,
     "return_sources": true
   }
   ↓
4. KAG/OpenSPG procesa con kg-solver:
   ├── Recupera entidades y relaciones relevantes
   ├── Aplica razonamiento multi-hop
   ├── Obtiene chunks y fuentes originales
   └── Retorna respuesta estructurada
   ↓
5. KAGClient recibe respuesta:
   {
     "answer": "El gateway expone los siguientes endpoints...",
     "sources": [
       {
         "source_path": "app/gateway/main.py",
         "start_line": 139,
         "end_line": 168,
         "entity_id": "endpoint:create_estimation",
         "chunk_text": "..."
       },
       ...
     ],
     "entities": [...],
     "relations": [...]
   }
   ↓
6. RetrievalService devuelve respuesta al Gateway
   Response: QueryResponse con answer + sources[]
```

---

## 6. Flujo de Generación Documental

```
1. Usuario solicita generación de documentación
   POST /api/v1/kag/generate-doc
   Body: { 
     "mode": "architecture",  // README, API, security, instalar, usage, etc.
     "output_format": "markdown"  // o "latex"
   }
   ↓
2. Gateway → Knowledge Service - DocumentationService
   ↓
3. DocumentationService prepara consultas basadas en el modo:
   ├── Mode "architecture":
   │   - "¿Cuál es la arquitectura de microservicios?"
   │   - "¿Cómo se comunican los servicios?"
   │   - "¿Qué infraestructura de soporte existe?"
   ├── Mode "API":
   │   - "¿Qué endpoints existen en cada servicio?"
   │   - "¿Qué esquemas de request/response usan?"
   └── Mode "security":
       - "¿Qué medidas de seguridad están implementadas?"
       - "¿Qué variables de entorno son críticas?"
   ↓
4. Para cada consulta, usa RetrievalService (flujo anterior)
   ├── Ejecutar consulta en KAG
   ├── Recuperar respuesta + fuentes
   └── Validar que hay fuentes (si no, indicar "Sin fuentes suficientes")
   ↓
5. Ensamblar documentación final:
   ├── Usar LLM (OpenAI/Anthropic) para generar texto fluido
   ├── INCLUIR CITAS OBLIGATORIAS por cada afirmación:
   │   [Fuente: app/gateway/main.py, líneas 139-168, entidad: endpoint:create_estimation]
   ├── Estructura del documento:
   │   # Título (ej. Arquitectura del Sistema)
   │   ## Sección 1
   │   Texto generado [Fuente: ...]
   │   ## Sección 2
   │   Texto generado [Fuente: ...]
   │   ## Referencias
   │   - Lista completa de fuentes utilizadas
   └── NUNCA inventar información sin fuente
   ↓
6. Retornar documentación generada
   Response: GenerateDocResponse {
     "content": "# Arquitectura...\n\n[Fuente: ...]",
     "sources": [...],
     "tokens_used": {...}
   }
```

---

## 7. Flujo de Actualización/Reindexación

```
1. Usuario solicita reindexación completa
   POST /api/v1/kag/reindex
   Body: { "force": true }  // Ignora hashes previos
   ↓
2. IngestionService:
   ├── Eliminar hashes previos de Redis (si force=true)
   ├── Volver a procesar TODOS los archivos
   └── Reenviar a RabbitMQ para indexación
   ↓
3. IndexingWorker procesa y re-indexa en KAG
   ├── KAG soporta actualización de knowledge base
   └── Reemplaza knowledge units existentes
   ↓
4. Usuario consulta estado
   GET /api/v1/kag/jobs/{job_id}
```

---

## 8. Gestión de Errores

### Estrategia de Resiliencia

| Escenario | Estrategia | Implementación |
|-----------|-------------|----------------|
| **KAG no disponible** | Fallback a LLM directo (si KAG_FALLBACK_TO_LLM_CONTEXT=true) | KAGClient retorna error, DocumentationService usa LLM con contexto limitado |
| **Timeout en KAG** | Reintentos con backoff | KAGClient con retries (KAG_RETRY_ATTEMPTS, KAG_RETRY_BACKOFF_SECONDS) |
| **Error en indexación** | RabbitMQ retry + DLQ | Usar topología retry+DLQ existente (reutilizar patrón de estimation-service) |
| **Archivo corrupto** | Log y continuar | IngestionService captura excepción, continua con siguientes archivos |
| **Chunking falla** | Usar chunk por defecto | Si falla división, tratar archivo completo como un chunk |

### Códigos de Error

| Código | Significado | Acción |
|--------|-------------|------|
| 503 | KAG service unavailable | Verificar conexión, reintentar |
| 504 | KAG timeout | Aumentar KAG_TIMEOUT_SECONDS o simplificar consulta |
| 422 | Invalid input | Validar request body |
| 500 | Internal error en indexación | Revisar logs, posible bug en mapping |

---

## 9. Seguridad

### Principios de Seguridad para KAG

1. **No exponer KAG directamente en producción**
   - KAG corre en Docker interno (puerto 8887)
   - Solo accesible desde documentador (misma red Docker)
   - Gateway actúa como proxy seguro

2. **Autenticación para endpoints de escritura**
   - POST /api/v1/kag/ingest → Requiere auth interna (opcional, configurable)
   - POST /api/v1/kag/reindex → Requiere auth (OBLIGATORIO)
   - GET /api/v1/kag/query → Público (o con rate limiting)

3. **Validación de Input**
   - Lista blanca de extensiones (DOC_ALLOWED_EXTENSIONS)
   - Lista negra de directorios (DOC_EXCLUDED_DIRS)
   - Sanitización de rutas (evitar path traversal)
   - Límite de tamaño por documento (ej. 10MB)

4. **No loguear secretos**
   - KAGClient enmascara API keys en logs
   - Usar `mask_sensitive_data()` de `app/shared/security.py`

5. **Timeouts obligatorios**
   - KAG_HTTP_TIMEOUT_SECONDS=60
   - Timeout en requests a KAG vía httpx

---

## 10. Observabilidad

### Métricas Prometheus (NUEVAS)

Reutilizar infraestructura existente en `app/shared/observability.py`:

```python
# Métricas de KAG
kag_health_status = Gauge('kag_health_status', 'KAG service health (0=down, 1=up)')
kag_ingestion_jobs_total = Counter('kag_ingestion_jobs_total', 'Total ingestion jobs', ['status'])
kag_indexed_documents_total = Counter('kag_indexed_documents_total', 'Total indexed documents')
kag_failed_documents_total = Counter('kag_failed_documents_total', 'Total failed documents')
kag_query_total = Counter('kag_query_total', 'Total KAG queries', ['mode'])
kag_query_latency_seconds = Histogram('kag_query_latency_seconds', 'KAG query latency')
kag_retrieval_sources_total = Histogram('kag_retrieval_sources_total', 'Sources retrieved per query')
kag_fallback_total = Counter('kag_fallback_total', 'Total fallbacks to LLM')
```

### Logs Estructurados (structlog)

```python
# Ejemplos de log
log.info("kag_health_check", status="healthy")
log.info("kag_ingestion_started", job_id="xxx", files_count=10)
log.info("kag_ingestion_completed", job_id="xxx", chunks_created=150)
log.info("kag_indexing_started", job_id="xxx")
log.error("kag_indexing_failed", job_id="xxx", error="...")
log.info("kag_query_started", query="...", mode="reasoning")
log.info("kag_query_completed", sources_count=5, latency_ms=1200)
log.info("kag_generation_completed", mode="architecture", tokens_used=1500)
```

---

## 11. Estrategia de Fallback (KAG no disponible)

```
IF KAG_ENABLED=false OR KAG health check fails:
    
    IF KAG_FALLBACK_TO_LLM_CONTEXT=true:
        - DocumentationService usa LLM directamente
        - Proporciona contexto limitado (archivos clave del proyecto)
        - Avisa al usuario: "KAG no disponible, usando modo fallback limitado"
        - NO inventa información
    
    ELSE:
        - Retorna error 503: "KAG service unavailable"
        - Sugiere verificar conexión: GET /api/v1/kag/health
```

---

## 12. Estrategia de Compatibilidad

### Lo que se MANTIENE (NO tocar):
✅ Endpoints existentes: `/api/v1/estimate/*`
✅ Estimation Service completo
✅ Configuración de LLM (OpenAI/Anthropic)
✅ RabbitMQ para estimaciones asíncronas
✅ Redis para estado de jobs de estimación
✅ MinIO para documentación LaTeX (manualTecnico/)
✅ Circuit breaker, rate limiting, CORS
✅ Prometheus metrics existentes

### Lo que se AÑADE (nuevo módulo):
🆕 Módulo `app/knowledge/` completo
🆕 Endpoints `/api/v1/kag/*`
🆕 Cola RabbitMQ para indexación KAG (`kag.index.queue`)
🆕 Keys Redis para jobs KAG (`kag:jobs:*`)
🆕 Configuración en `.env` (sección KAG)
🆕 Docker Compose para KAG (`docker-compose.kag.yml`)

---

## 13. Estructura de Directorios Propuesta

```
app/
├── knowledge/                      # NUEVO MÓDULO
│   ├── __init__.py
│   ├── config.py                   # Settings para KAG (pydantic-settings)
│   ├── schemas.py                  # Pydantic schemas para KAG
│   ├── clients/
│   │   ├── __init__.py
│   │   └── kag_client.py          # Cliente HTTP para KAG/OpenSPG
│   ├── services/
│   │   ├── __init__.py
│   │   ├── ingestion_service.py    # Lógica de ingesta documental
│   │   ├── indexing_service.py     # Mapeo y envío a KAG
│   │   ├── retrieval_service.py    # Consultas a KAG
│   │   ├── documentation_service.py # Generación de documentación
│   │   ├── source_resolver.py     # Resolución de fuentes
│   │   └── schema_mapper.py       # Mapeo a esquema KAG
│   ├── routers/
│   │   ├── __init__.py
│   │   └── knowledge.py           # Endpoints FastAPI /api/v1/kag/*
│   └── workers/
│       ├── __init__.py
│       └── indexing_worker.py      # Consumidor RabbitMQ para indexación
│
├── gateway/                        # EXISTENTE (solo añadir router)
│   └── main.py                     # + include(knowledge_router)
│
├── estimation/                     # EXISTENTE (sin cambios)
├── shared/                         # EXISTENTE (reutilizar)
│   ├── observability.py            # + métricas KAG
│   └── security.py                # + validaciones KAG
```

---

## 14. Resumen de Decisiones Arquitectónicas

| Decisión | Justificación |
|----------|-----------------|
| **Módulo aislado `app/knowledge/`** | Sigue patrón de `app/estimation/` y `app/gateway/`. Facilita mantenimiento y testing. |
| **KAG como servicio externo (Docker)** | Desacopla versiones de KAG de la app. Facilita upgrades independientes. |
| **HttpAPI para integración KAG** | Más estándar y testeable que usar librería Python acoplada. |
| **RabbitMQ para indexación asíncrona** | Reutiliza infraestructura existente. Patrón testeado en estimation-service. |
| **Redis para estado de jobs KAG** | Consistencia: misma tecnología que para estimation jobs. |
| **MinIO para documentos originales** | Ya está en el stack. S3-compatible facilita integración. |
| **Fallback a LLM si KAG falla** | Graceful degradation. Sistema sigue operativo aunque KAG esté caído. |
| **No tocar endpoints existentes** | Compatibilidad hacia atrás. Estimaciones siguen funcionando igual. |

---

## 15. Siguientes Pasos

1. ✅ FASE 0: Auditoría (COMPLETADA)
2. ⏳ FASE 1: Investigación OpenSPG/KAG (en progreso - sub-agente)
3. ✅ FASE 2: Arquitectura (COMPLETADA - este documento)
4. ⏳ FASE 3: Modelo de Conocimiento (a continuación)
5. ⏳ FASE 4-15: Implementación paso a paso

---

> "Una buena arquitectura no es la que usa las tecnologías más modernas, sino la que permite que el sistema evolucione sin romperse." — Arquitecto Senior
