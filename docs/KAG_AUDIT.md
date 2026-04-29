# KAG_AUDIT.md — Auditoría Inicial del Proyecto Documentador

> **Fecha:** 2026-04-28  
> **Auditor:** Arquitecto Senior de IA  
> **Objetivo:** Integrar KAG/OpenSPG como capa de conocimiento para documentación técnica automatizada

---

## 1. Árbol del Proyecto

```
documentador-main/
├── app/
│   ├── __init__.py
│   ├── config.py                    # Re-exporta Settings de gateway
│   ├── main.py                      # Compatibilidad: apunta a gateway
│   ├── context/
│   │   ├── __init__.py
│   │   └── examples.py
│   ├── estimation/                   # Microservicio de estimación
│   │   ├── __init__.py
│   │   ├── config.py                 # Settings con pydantic-settings
│   │   ├── main.py                   # FastAPI app (puerto 8001)
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   └── llm_service.py
│   │   └── messaging/
│   │       ├── __init__.py
│   │       ├── outbox_store.py
│   │       ├── rabbitmq.py
│   │       └── redis_job_store.py
│   ├── gateway/                      # API Gateway
│   │   ├── __init__.py
│   │   ├── config.py                 # Settings con pydantic-settings
│   │   ├── main.py                   # FastAPI app (puerto 8000)
│   │   ├── clients/
│   │   │   ├── __init__.py
│   │   │   └── estimation_client.py
│   │   └── resilience/
│   │       ├── __init__.py
│   │       └── circuit_breaker.py
│   ├── routers/
│   │   ├── __init__.py
│   │   └── estimations.py
│   ├── schemas/
│   │   ├── __init__.py
│   │   └── estimation.py
│   ├── services/
│   │   ├── __init__.py
│   │   └── llm_service.py
│   └── shared/                        # Código compartido
│       ├── __init__.py
│       ├── observability.py           # Prometheus + structlog + request IDs
│       ├── schemas/
│       │   ├── __init__.py
│       │   └── estimation.py          # Schemas duplicados (también en app/schemas/)
│       └── security.py                # Rate limiting, sanitización, auth
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_gateway_integration.py
│   ├── test_health.py
│   ├── test_redis_job_store.py
│   ├── test_security.py
│   └── test_security_advanced.py
├── docs/
│   ├── architecture/
│   │   ├── phase4_macro_integration.md
│   │   └── phase4_macro_integration.tikz
│   ├── manual-proyecto/               # Documentación LaTeX existente
│   ├── manualTecnico/                # Documentación técnica (LaTeX)
│   └── (nuevos docs KAG aquí)
├── scripts/
│   ├── generate-ontology-latex.js
│   └── security_audit.py
├── .env.example
├── docker-compose.yml
├── Dockerfile
├── pyproject.toml
└── README.md
```

---

## 2. Servicios Actuales

| Servicio | Tecnología | Puerto | Descripción |
|----------|------------|---------|-------------|
| **api-gateway** | FastAPI 0.110+ | 8000 | API pública, circuit breaker, rate limiting |
| **estimation-service** | FastAPI 0.110+ | 8001 | Procesamiento de estimaciones, LLM (OpenAI/Anthropic) |
| **redis** | Redis 7-alpine | 6379 | Estado de jobs asíncronos, outbox store |
| **rabbitmq** | RabbitMQ 3-management | 5672/15672 | Mensajería asíncrona con retry+DLQ |
| **minio** | MinIO latest | 9000/9001 | Almacenamiento S3-compatible para documentos |

---

## 3. Endpoints Actuales

### Gateway (puerto 8000)
| Método | Endpoint | Descripción |
|--------|----------|-------------|
| POST | `/api/v1/estimate` | Estimación síncrona (proxied a estimation-service) |
| POST | `/api/v1/estimate/async` | Estimación asíncrona (encolado en RabbitMQ) |
| GET | `/api/v1/estimate/{job_id}` | Estado de job asíncrono |
| GET | `/health` | Health check con estado de circuit breaker |
| GET | `/metrics` | Métricas Prometheus (via observability middleware) |

### Estimation Service (puerto 8001 — Interno)
| Método | Endpoint | Descripción |
|--------|----------|-------------|
| POST | `/internal/v1/estimate` | Generación de estimación (requiere x-internal-api-key) |
| POST | `/internal/v1/estimate/async` | Acepta job asíncrono (requiere auth) |
| GET | `/internal/v1/jobs/{job_id}` | Estado de job (requiere auth) |
| GET | `/health` | Health check con estado de Redis |
| GET | `/metrics` | Métricas Prometheus |

---

## 4. Modelos/Schemas Actuales

### `app/shared/schemas/estimation.py` (y duplicado en `app/schemas/estimation.py`)
```python
class EstimationRequest(BaseModel):
    transcription: str  # 50-25000 caracteres

class TokenUsage(BaseModel):
    input_tokens: int
    output_tokens: int
    total_tokens: int

class EstimationResponse(BaseModel):
    estimation: str       # Markdown generado
    model: str           # LLM model usado
    provider: str        # openai/anthropic
    usage: TokenUsage

class AsyncEstimationAccepted(BaseModel):
    job_id: str
    status: Literal["queued"]
    correlation_id: str

class AsyncEstimationStatus(BaseModel):
    job_id: str
    status: Literal["queued", "processing", "completed", "failed"]
    progress: int        # 0-100
    correlation_id: str
    created_at: str
    updated_at: str
    result: EstimationResponse | None
    error: str | None
```

---

## 5. Configuración Actual

### Gateway (`app/gateway/config.py`)
- `APP_ENV`: development/staging/production
- `CORS_ALLOWED_ORIGINS`: Lista de orígenes separados por coma
- `RATE_LIMIT_PER_MINUTE`: 30
- `RATE_LIMIT_PER_HOUR`: 200
- `INTERNAL_API_KEY`: Auto-generada con `secrets.token_urlsafe(32)`
- `INTERNAL_AUTH_ENABLED`: True
- `ESTIMATION_SERVICE_URL`: http://estimation-service:8001
- Timeouts: connect=2s, read=10s, write=5s, pool=2s
- Circuit breaker: failure_threshold=5, recovery_timeout=30s, half_open_success=2

### Estimation Service (`app/estimation/config.py`)
- `LLM_PROVIDER`: openai/anthropic
- `LLM_MODEL`: gpt-4o-mini
- `TRANSCRIPTION_MAX_LENGTH`: 25000
- `RABBITMQ_ENABLED`: false (por defecto)
- `RABBITMQ_URL`: amqp://guest:guest@rabbitmq:5672/
- Redis: REDIS_URL=redis://redis:6379/0
- Outbox: key_prefix=estimation:outbox

### Variables en `.env.example`
Secciones bien organizadas:
1. Rate Limiting
2. Autenticación Interna (INTERNAL_API_KEY)
3. CORS
4. LLM Provider (OPENAI_API_KEY, ANTHROPIC_API_KEY)
5. Aplicación (APP_ENV, LOG_LEVEL)
6. Microservicios routing
7. Asynchronous messaging (RabbitMQ)
8. Async job state (Redis)
9. Documentación en MinIO

---

## 6. Tests Existentes

| Archivo | Descripción |
|---------|-------------|
| `tests/conftest.py` | Fixture de TestClient para app.main:app |
| `tests/test_gateway_integration.py` | Integración gateway con latencia/fallos/propagación de IDs |
| `tests/test_health.py` | Health checks para gateway y estimation |
| `tests/test_redis_job_store.py` | Persistencia de estado asíncrono en Redis (sin infra externa) |
| `tests/test_security.py` | Rate limiting, sanitización, auth |
| `tests/test_security_advanced.py` | Pruebas avanzadas de seguridad |

**Cobertura relevante:**
- Comportamiento del circuit breaker (apertura y recuperación)
- Integración gateway ↔ estimation-service
- Propagación de x-request-id y x-correlation-id
- Persistencia de jobs en Redis sin depender de infraestructura externa en tests

---

## 7. Flujo Actual de Estimación

### Síncrono
```
Usuario → POST /api/v1/estimate (gateway)
         → Circuit Breaker check
         → Forward a POST /internal/v1/estimate (estimation-service)
         → LLM Service genera estimación (OpenAI/Anthropic)
         → Respuesta con EstimationResponse
```

### Asíncrono
```
Usuario → POST /api/v1/estimate/async (gateway)
         → Circuit Breaker check
         → Crea job_id, correlation_id
         → Si RABBITMQ_ENABLED:
             → Guarda en Redis outbox (estimation:outbox)
             → Outbox dispatcher publica a RabbitMQ
             → Consumer en estimation-service procesa mensaje
         → Si NO RABBITMQ_ENABLED:
             → create_task() ejecuta _run_estimation_job()
         → GET /api/v1/estimate/{job_id} para consultar estado
```

### Estados de Job
`queued` → `processing` → `completed` / `failed`

---

## 8. Flujo Actual de MinIO

```
Docker Compose:
  minio: Puerto 9000 (API), 9001 (Consola)
  minio-init: Crea bucket automáticamente (MINIO_DOCS_BUCKET)

Configuración:
  MINIO_ENDPOINT=http://minio:9000
  MINIO_PUBLIC_ENDPOINT=http://localhost:9000
  MINIO_ROOT_USER=minioadmin
  MINIO_ROOT_PASSWORD=changeme-minio-strong-password
  MINIO_DOCS_BUCKET=atlas-documentacion
  MINIO_DOCS_PREFIX=manuales/

Integración actual:
  - Bucket creado automáticamente al arrancar
  - Acceso vía consola en http://localhost:9001
  - Documentación LaTeX almacenada en bucket S3-compatible
```

---

## 9. Flujo Actual RabbitMQ/Redis

### RabbitMQ
```
Topología:
  - Exchange: estimation.jobs
  - Queue: estimation.jobs.queue
  - Routing key: estimation.requested
  - Retry Exchange: estimation.jobs.retry
  - Retry Queue: estimation.jobs.retry.queue
  - DLQ Exchange: estimation.jobs.dlq
  - DLQ Queue: estimation.jobs.dlq.queue

Comportamiento:
  - Max retries: 5
  - Base retry delay: 1000ms (exponencial)
  - Consumidor en estimation-service procesa mensajes
```

### Redis
```
Propósitos:
  1. Job Store (estimation:job):
     - create_pending(job_id, correlation_id)
     - set_processing(job_id)
     - set_completed(job_id, result)
     - set_failed(job_id, error)
     - get(job_id) → AsyncEstimationStatus
     - TTL: 86400 segundos (24 horas)
  
  2. Outbox Store (estimation:outbox):
     - enqueue(event_id, payload, correlation_id)
     - claim_pending(batch_size) → lista de eventos
     - mark_sent(event_id)
     - requeue(event_id, error) → para reintentos
```

---

## 10. Puntos de Integración KAG (Sin Romper Arquitectura)

### ✅ Dónde Integrar

| Componente | Acción | Por Qué |
|------------|--------|---------|
| **Nuevo módulo `app/knowledge/`** | Crear estructura completa | Seguir patrón de `app/estimation/` y `app/gateway/` |
| **`app/knowledge/config.py`** | Settings para KAG | Reutilizar pydantic-settings, mantener consistencia |
| **`app/knowledge/clients/kag_client.py`** | Cliente HTTP para KAG | Aislado, siguiendo patrón de `estimation_client.py` |
| **`app/knowledge/services/`** | Lógica de ingesta, indexación, retrieval | Separación de responsabilidades |
| **`app/knowledge/routers/knowledge.py`** | Endpoints `/api/v1/kag/*` | Exponer vía gateway, mantener consistencia |
| **`app/knowledge/workers/`** | Worker para indexación asíncrona | Reutilizar RabbitMQ/Redis existentes |
| **`.env.example`** | Añadir sección KAG | Mantener organización por secciones |
| **`docker-compose.kag.yml`** | Servicios OpenSPG/KAG | Separado del compose principal |
| **`app/shared/observability.py`** | Añadir métricas KAG | Reutilizar infraestructura Prometheus existente |

### ❌ Dónde NO Tocar

- `app/gateway/main.py` → Solo añadir router, no modificar lógica existente
- `app/estimation/` → Mantener intacto, KAG es un servicio paralelo
- `app/shared/security.py` → Solo reutilizar utilidades, no modificar
- `app/main.py` → Solo añadir inclusión de router KAG si es necesario

---

## 11. Riesgos Técnicos

### 🔴 Alto Riesgo
1. **API de KAG no documentada completamente**
   - **Mitigación:** Levantar servicio, inspeccionar rutas, usar `/openapi.json` o `/docs`
   - **Fallback:** Usar `openspg-kag` como librería Python si HTTP API no es suficiente

2. **Conflictos de puertos**
   - KAG usa puerto 8887 por defecto
   - **Mitigación:** Verificar que no colisiona con servicios actuales

3. **Dependencias Python**
   - `openspg-kag` puede tener conflictos con fastapi, pydantic, etc.
   - **Mitigación:** Probar instalación en entorno aislado primero, usar `pip check`

### 🟡 Riesgo Medio
4. **Docker networking**
   - KAG necesita acceder a MinIO y posiblemente Redis
   - **Mitigación:** Usar misma red Docker `estimation-network`

5. **Complejidad de schema-constrained extraction**
   - KAG requiere definir esquemas de conocimiento
   - **Mitigación:** Empezar con esquema mínimo, iterar

6. **Ingesta de documentos grandes**
   - PDFs, DOCs pueden ser pesados
   - **Mitigación:** Límites de tamaño, streaming, chunking controlado

### 🟢 Riesgo Bajo
7. **Observabilidad**
   - **Mitigación:** Reutilizar `structlog` y Prometheus existentes

8. **Tests**
   - **Mitigación:** Mockear KAG/OpenSPG, no depender de servicios reales

---

## 12. Decisiones Tomadas

### Decisiones de Arquitectura
1. ✅ **KAG como servicio externo (Docker) + adaptador Python interno**
   - Opción preferida: HttpAPI
   - Alternativa: `openspg-kag` como dependencia Python (aislada)

2. ✅ **Módulo `app/knowledge/` aislado**
   - No mezclar con código existente de estimación o gateway

3. ✅ **Reutilizar infraestructura existente**
   - RabbitMQ para colas de indexación
   - Redis para estado de jobs KAG
   - MinIO para documentos originales
   - Prometheus para métricas

4. ✅ **Compatibilidad hacia atrás**
   - Endpoints existentes NO se tocan
   - Nuevos endpoints bajo `/api/v1/kag/*`
   - Gateway enruta a knowledge service si corresponde

### Decisiones de Implementación
5. ✅ **Configuración via pydantic-settings**
   - Seguir patrón de `app/gateway/config.py` y `app/estimation/config.py`

6. ✅ **Healthcheck para KAG**
   - Verificar conexión antes de operaciones
   - Modo fallback si KAG no disponible

7. ✅ **Rate limiting y seguridad**
   - Reutilizar `app/shared/security.py`
   - No exposar KAG directamente en producción

8. ✅ **Tests con pytest**
   - Mockear KAG client
   - Probar ingesta, chunking, consultas
   - Mantener cobertura de código existente

---

## 13. Próximos Pasos (FASE 1+)

1. ✅ **FASE 0** — Auditoría inicial (COMPLETADA)
2. ⏳ **FASE 1** — Investigación técnica de OpenSPG/KAG
3. ⏳ **FASE 2** — Diseño de arquitectura KAG
4. ⏳ **FASE 3** — Modelo de conocimiento (esquemas)
5. ⏳ **FASE 4** — Variables de entorno
6. ⏳ **FASE 5** — Docker Compose para KAG
7. ⏳ **FASE 6** — Cliente KAG interno
8. ⏳ **FASE 7** — Ingesta documental
9. ⏳ **FASE 8** — Consulta y generación documental
10. ⏳ **FASE 9** — Endpoints nuevos
11. ⏳ **FASE 10** — Seguridad
12. ⏳ **FASE 11** — Observabilidad
13. ⏳ **FASE 12** — Tests
14. ⏳ **FASE 13** — Documentación final
15. ⏳ **FASE 14** — Comandos de validación
16. ⏳ **FASE 15** — Criterios de aceptación

---

## 14. Resumen Ejecutivo

El proyecto **documentador** tiene una arquitectura de microservicios bien estructurada, con:
- ✅ **Separación clara** de responsabilidades (gateway, estimation, shared)
- ✅ **Configuración moderna** con pydantic-settings
- ✅ **Seguridad integrada** (rate limiting, auth interna, CORS, sanitización)
- ✅ **Observabilidad completa** (Prometheus, structlog, request IDs)
- ✅ **Resiliencia** (circuit breaker, outbox pattern, RabbitMQ con retry+DLQ)
- ✅ **Infraestructura lista** (Redis, RabbitMQ, MinIO)

La integración de KAG/OpenSPG es **ALTAMENTE VIABLE** siguiendo el patrón de módulo aislado (`app/knowledge/`), reutilizando la infraestructura existente y manteniendo compatibilidad hacia atrás.

**El plan de ejecución está validado y listo para proceder con FASE 1.**

---

> "La arquitectura no es lo que se ve al principio, es lo que permite que el sistema crezca sin colapsar." — Arquitecto Senior
