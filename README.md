# Proyecto Atlas (Plataforma Smart City)

Este repositorio contiene documentacion tecnica en LaTeX y una implementacion de referencia en Python para estimaciones asistidas por IA.

## Arquitectura de microservicios (Python)

La aplicacion Python se ha reestructurado en dos microservicios desacoplados:

- api-gateway (FastAPI, puerto 8000): expone API publica sincronica y asincronica.
- estimation-service (FastAPI, puerto 8001): expone API interna y procesa trabajos de estimacion.
- rabbitmq (puerto 5672, panel 15672): desacopla la carga asincronica de estimaciones largas.
- redis (puerto 6379): persiste estado de jobs asincronos y cola outbox.

Flujos:

- Sincrono: POST /api/v1/estimate -> POST /internal/v1/estimate
- Asincrono: POST /api/v1/estimate/async -> cola RabbitMQ -> worker -> GET /api/v1/estimate/{job_id}

Resiliencia:

- Gateway con timeouts estrictos y circuit breaker (fail-fast en 503 cuando downstream esta degradado).
- Publicacion asincronica con patron Outbox en Redis para entrega eventual.
- RabbitMQ con topologia main + retry + DLQ y reintentos exponenciales en consumidor.

Observabilidad distribuida:

- Propagacion de x-request-id y x-correlation-id entre gateway y estimation-service.
- Metricas Prometheus por servicio en /metrics.
- Estado del circuit breaker visible en /health del gateway.

Contratos compartidos:

- app/shared/schemas/estimation.py

Entrypoints:

- Gateway: app.gateway.main:app
- Estimation service: app.estimation.main:app

Compatibilidad:

- app.main:app apunta al gateway para no romper arranques previos.

## Ejecutar con Docker Compose

```bash
docker compose up --build
```

Servicios:

- Gateway: <http://localhost:8000/health>
- Estimation service: <http://localhost:8001/health>
- RabbitMQ Management: <http://localhost:15672>
- Redis: <redis://localhost:6379/0>
- MinIO API (S3 compatible): <http://localhost:9000>
- MinIO Console: <http://localhost:9001>

## Ejecutar ambos sistemas (aplicacion + documentacion en MinIO)

1. Copiar variables base y ajustar credenciales:

```bash
cp .env.example .env
```

1. Levantar stack completo:

```bash
docker compose up --build
```

1. Verificar MinIO:

- Consola: <http://localhost:9001>
- Usuario: valor de MINIO_ROOT_USER
- Password: valor de MINIO_ROOT_PASSWORD
- Bucket de documentacion inicializado automaticamente: valor de MINIO_DOCS_BUCKET

Con esto quedan ejecutandose en paralelo:

- Sistema de microservicios (gateway + estimation-service + Redis + RabbitMQ)
- Sistema de almacenamiento de documentacion (MinIO)

Endpoints principales:

- POST /api/v1/estimate
- POST /api/v1/estimate/async
- GET /api/v1/estimate/{job_id}
- GET /metrics (en gateway y estimation-service)

## Knowledge Augmented Generation con OpenSPG/KAG

El documentador ahora incluye **KAG (Knowledge Augmented Generation)** usando **OpenSPG** para generar documentación técnica fundamentada en conocimiento estructurado.

### ¿Qué es KAG?
KAG es un sistema de generación aumentada por conocimiento que construye un **grafo de conocimiento** a partir de documentos técnicos, código fuente y configuraciones, permitiendo:

- Consultas técnicas con **razonamiento multi-hop**
- Generación de documentación con **citas trazables** (archivo, línea, sección)
- Nunca inventar información — **todo se fundamenta en evidencias**

### Arquitectura KAG
```
Usuario → api-gateway → knowledge-service (nuevo módulo)
                           ↓
                    KAG/OpenSPG (Docker externo)
                           ↓
                    MinIO (documentos originales)
                    RabbitMQ (indexación asíncrona)
                    Redis (estado de jobs)
```

### Endpoints KAG (nuevos)
- `POST /api/v1/kag/ingest` — Ingesta documentos del proyecto
- `POST /api/v1/kag/reindex` — Fuerza reindexación
- `POST /api/v1/kag/query` — Consulta técnica con fuentes
- `POST /api/v1/kag/generate-doc` — Genera documentación (README, arquitectura, API, etc.)
- `GET /api/v1/kag/jobs/{job_id}` — Estado de job
- `GET /api/v1/kag/sources/{source_id}` — Referencia a fuente

### Configuración
Ver `docs/KAG_IMPLEMENTATION_GUIDE.md` para configurar:
- `.env` con variables KAG
- `docker-compose.kag.yml` para levantar OpenSPG/KAG
- Ingesta de documentos y generación de documentación

### Documentación
- `docs/KAG_AUDIT.md` — Auditoría inicial
- `docs/KAG_ARCHITECTURE.md` — Arquitectura KAG
- `docs/KAG_SCHEMA.md` — Modelo de conocimiento
- `docs/KAG_SECURITY.md` — Seguridad
- `docs/KAG_IMPLEMENTATION_GUIDE.md` — Guía de implementación
- `docs/KAG_OPERATIONS.md` — Operaciones
- `docs/KAG_ROADMAP.md` — Roadmap futuro

## Variables de entorno clave

Gateway:

- ESTIMATION_SERVICE_URL
- GATEWAY_TIMEOUT_CONNECT_SECONDS
- GATEWAY_TIMEOUT_READ_SECONDS
- GATEWAY_TIMEOUT_WRITE_SECONDS
- GATEWAY_TIMEOUT_POOL_SECONDS
- GATEWAY_CIRCUIT_BREAKER_FAILURE_THRESHOLD
- GATEWAY_CIRCUIT_BREAKER_RECOVERY_TIMEOUT_SECONDS
- GATEWAY_CIRCUIT_BREAKER_HALF_OPEN_SUCCESS_THRESHOLD

Estimation-service / mensajeria:

- RABBITMQ_ENABLED
- RABBITMQ_URL
- RABBITMQ_EXCHANGE
- RABBITMQ_QUEUE
- RABBITMQ_ROUTING_KEY
- RABBITMQ_RETRY_EXCHANGE
- RABBITMQ_RETRY_QUEUE
- RABBITMQ_DLQ_EXCHANGE
- RABBITMQ_DLQ_QUEUE
- RABBITMQ_MAX_RETRIES
- RABBITMQ_BASE_RETRY_DELAY_MS
- REDIS_URL
- REDIS_JOB_KEY_PREFIX
- OUTBOX_KEY_PREFIX
- OUTBOX_DISPATCH_BATCH_SIZE
- OUTBOX_DISPATCH_INTERVAL_SECONDS

## Ejecutar en local (sin Docker)

```bash
uvicorn app.estimation.main:app --host 0.0.0.0 --port 8001 --reload
uvicorn app.gateway.main:app --host 0.0.0.0 --port 8000 --reload
```

## Tests

```bash
pytest -q
```

Cobertura relevante:

- Integracion gateway con latencia/fallos/propagacion de IDs.
- Comportamiento del circuit breaker (apertura y recuperacion).
- Persistencia de estado asincrono en Redis (job store) sin depender de infraestructura externa en tests.
Fin de la guia operativa.
