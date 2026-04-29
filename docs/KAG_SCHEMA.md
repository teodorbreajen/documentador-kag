# KAG_SCHEMA.md — Modelo de Conocimiento para Documentación Técnica

> **Fecha:** 2026-04-28  
> **Arquitecto:** Arquitecto Senior de IA  
> **Propósito:** Definir entidades, relaciones y propiedades para KAG/OpenSPG

---

## 1. Introducción al Modelo de Conocimiento

KAG utiliza **schema-constrained extraction** para construir un grafo de conocimiento estructurado. El modelo debe capturar:

1. **Estructura del proyecto** (módulos, archivos, código)
2. **Configuración** (variables de entorno, servicios)
3. **Comunicación** (endpoints, colas, almacenamiento)
4. **Documentación** (manuales, diagramas, secciones)
5. **Evidencias** (chunks con fuentes trazables)

---

## 2. Entidades del Modelo (Knowledge Units)

### 2.1 Entidades de Proyecto

#### **Project** (Proyecto)
Representa el proyecto completo.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | Identificador único (ej. "documentador") |
| `name` | string | Nombre del proyecto |
| `type` | string | "project" |
| `description` | string | Descripción del proyecto |
| `version` | string | Versión actual |
| `source_path` | string | Ruta raíz del proyecto |
| `source_hash` | string | Hash del estado actual |
| `created_at` | datetime | Fecha de creación |
| `updated_at` | datetime | Última actualización |
| `confidence` | float | Confianza de extracción (0.0-1.0) |
| `metadata` | dict | Lenguaje, framework, etc. |

#### **Repository** (Repositorio)
Si el proyecto está en múltiples repos, cada uno es una entidad.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | URL o identificador |
| `name` | string | Nombre del repo |
| `type` | string | "repository" |
| `url` | string | URL (ej. https://github.com/user/repo) |
| `branch` | string | Rama principal |
| `source_path` | string | Ruta local |
| ... | ... | (propiedades base) |

---

### 2.2 Entidades de Código

#### **Module** (Módulo)
Agrupación lógica de archivos (ej. `app/gateway/`, `app/estimation/`).

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "module:gateway" |
| `name` | string | "gateway" |
| `type` | string | "module" |
| `description` | string | Propósito del módulo |
| `source_path` | string | Ruta del módulo |
| ... | ... | (propiedades base) |

#### **Package** (Paquete)
Dependencias externas en `pyproject.toml` o `requirements.txt`.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "package:fastapi" |
| `name` | string | "fastapi" |
| `type` | string | "package" |
| `version` | string | Versión (ej. ">=0.110") |
| `source_path` | string | Archivo de dependencias |
| ... | ... | (propiedades base) |

#### **File** (Archivo)
Archivos de código, configuración, documentación.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "file:app/gateway/main.py" |
| `name` | string | "main.py" |
| `type` | string | "file" |
| `path` | string | **Ruta completa relativa** |
| `language` | string | "python", "yaml", "markdown", etc. |
| `extension` | string | ".py", ".yml", ".md" |
| `size` | int | Tamaño en bytes |
| `sha256` | string | Hash del contenido |
| `last_modified` | datetime | Última modificación |
| `source_path` | string | Igual que `path` |
| ... | ... | (propiedades base) |

#### **Class** (Clase)
Clases definidas en el código.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "class:app.gateway.config.Settings" |
| `name` | string | "Settings" |
| `type` | string | "class" |
| `module` | string | Módulo contenedor |
| `file_path` | string | Archivo donde se define |
| `bases` | list[string] | Clases padres |
| `methods` | list[string] | Métodos definidos |
| ... | ... | (propiedades base) |

#### **Function** (Función)
Funciones de nivel superior.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "func:app.gateway.clients.estimation_client.request_estimation" |
| `name` | string | "request_estimation" |
| `type` | string | "function" |
| `file_path` | string | Archivo |
| `line_start` | int | Línea inicial |
| `line_end` | int | Línea final |
| `parameters` | list[string] | Parámetros |
| `return_type` | string | Tipo de retorno |
| ... | ... | (propiedades base) |

#### **Method** (Método)
Métodos de clase.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "method:Settings.get_settings" |
| `name` | string | "get_settings" |
| `type` | string | "method" |
| `class_id` | string | Clase contenedora |
| ... | ... | (propiedades base de Function) |

---

### 2.3 Entidades de API

#### **Endpoint** (Endpoint de API)
Rutas expuestas por FastAPI.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "endpoint:POST:/api/v1/estimate" |
| `name` | string | "/api/v1/estimate" |
| `type` | string | "endpoint" |
| `method` | string | "GET", "POST", "PUT", "DELETE" |
| `path` | string | Ruta del endpoint |
| `service` | string | "gateway" o "estimation-service" |
| `auth_required` | bool | Si requiere autenticación |
| `request_schema` | string | ID del schema de request |
| `response_schema` | string | ID del schema de response |
| `file_path` | string | Archivo donde se define |
| `line_start` | int | Línea inicial |
| `line_end` | int | Línea final |
| ... | ... | (propiedades base) |

#### **RequestSchema** (Schema de Request)
Modelos Pydantic para requests.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "schema:EstimationRequest" |
| `name` | string | "EstimationRequest" |
| `type` | string | "request_schema" |
| `fields` | list[dict] | Campos del schema |
| ... | ... | (propiedades base) |

#### **ResponseSchema** (Schema de Response)
Modelos Pydantic para responses.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "schema:EstimationResponse" |
| `name` | string | "EstimationResponse" |
| `type` | string | "response_schema" |
| ... | ... | (propiedades base similar a RequestSchema) |

---

### 2.4 Entidades de Infraestructura

#### **ConfigVariable** (Variable de Configuración)
Variables de entorno y settings.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "config:REDIS_URL" |
| `name` | string | "REDIS_URL" |
| `type` | string | "config_variable" |
| `value` | string | Valor (enmascarado en logs) |
| `source` | string | ".env", "pyproject.toml", etc. |
| `service` | string | Servicio que la usa |
| `is_secret` | bool | Si es secreta |
| ... | ... | (propiedades base) |

#### **DockerService** (Servicio Docker)
Servicios definidos en `docker-compose.yml`.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "docker:redis" |
| `name` | string | "redis" |
| `type` | string | "docker_service" |
| `image` | string | Imagen Docker |
| `port_mappings` | list[string] | Mapeo de puertos |
| `environment` | dict | Variables de entorno |
| `depends_on` | list[string] | Dependencias |
| ... | ... | (propiedades base) |

#### **Queue** (Cola de Mensajería)
RabbitMQ queues, exchanges, etc.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "queue:estimation.jobs.queue" |
| `name` | string | "estimation.jobs.queue" |
| `type` | string | "queue" |
| `exchange` | string | Exchange asociado |
| `routing_key` | string | Routing key |
| ... | ... | (propiedades base) |

#### **CacheStore** (Almacenamiento de Caché)
Redis, Valkey, Memcached.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "cache:redis" |
| `name` | string | "redis" |
| `type` | string | "cache_store" |
| `url` | string | URL de conexión |
| `purpose` | string | "job_store", "outbox", etc. |
| ... | ... | (propiedades base) |

#### **ObjectStorageBucket** (Bucket de Almacenamiento)
MinIO/S3 buckets.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "bucket:atlas-documentacion" |
| `name` | string | "atlas-documentacion" |
| `type` | string | "object_storage_bucket" |
| `endpoint` | string | MinIO endpoint |
| `prefix` | string | Prefijo de almacenamiento |
| ... | ... | (propiedades base) |

---

### 2.5 Entidades de Dependencias y Calidad

#### **Dependency** (Dependencia)
Relación entre servicios o módulos.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "dep:gateway->estimation-service" |
| `name` | string | "estimation-service" |
| `type` | string | "dependency" |
| `source` | string | Servicio origen |
| `target` | string | Servicio destino |
| `protocol` | string | "http", "amqp", "redis" |
| ... | ... | (propiedades base) |

#### **Test** (Prueba)
Archivos de test y casos de prueba.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "test:tests/test_health.py" |
| `name` | string | "test_health.py" |
| `type` | string | "test" |
| `file_path` | string | Ruta del test |
| `validates` | list[string] | Qué valida (endpoints, servicios) |
| `framework` | string | "pytest" |
| ... | ... | (propiedades base) |

#### **Requirement** (Requisito)
Requisitos funcionales o no funcionales.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "req:estimation-async" |
| `name` | string | "Estimación asíncrona" |
| `type` | string | "requirement" |
| `description` | string | Descripción del requisito |
| `priority` | string | "high", "medium", "low" |
| ... | ... | (propiedades base) |

---

### 2.6 Entidades de Documentación

#### **TechnicalDecision** (Decisión Técnica)
Decisiones de arquitectura (ADR - Architecture Decision Records).

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "decision:circuit-breaker" |
| `name` | string | "Uso de Circuit Breaker en Gateway" |
| `type` | string | "technical_decision" |
| `context` | string | Contexto de la decisión |
| `decision` | string | Decisión tomada |
| `consequences` | string | Consecuencias |
| `date` | datetime | Fecha |
| ... | ... | (propiedades base) |

#### **Document** (Documento)
Manuales, documentación LaTeX, README, etc.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "doc:README.md" |
| `name` | string | "README.md" |
| `type` | string | "document" |
| `format` | string | "markdown", "latex", "pdf" |
| `source_path` | string | Ruta del documento |
| `minio_key` | string | Clave en MinIO (si aplica) |
| ... | ... | (propiedades base) |

#### **Section** (Sección)
Secciones dentro de un documento.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "section:intro" |
| `name` | string | "Introducción" |
| `type` | string | "section" |
| `document_id` | string | Documento padre |
| `level` | int | Nivel de encabezado (1-6) |
| `order` | int | Orden dentro del documento |
| ... | ... | (propiedades base) |

#### **Chunk** (Fragmento de Texto)
Fragmentos indexados con fuente trazable.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "chunk:xxx" (hash) |
| `name` | string | "chunk_N" |
| `type` | string | "chunk" |
| `text` | string | **Texto del fragmento** |
| `source_path` | string | **Archivo/documento origen** |
| `start_line` | int | Línea inicial (si aplica) |
| `end_line` | int | Línea final (si aplica) |
| `page` | int | Página (para PDFs) |
| `section_title` | string | Título de sección |
| `hash` | string | Hash del texto |
| `embedding_id` | string | ID de embedding (si aplica) |
| `token_count` | int | Tokens estimados |
| ... | ... | (propiedades base) |

#### **SourceReference** (Referencia a Fuente)
Puntero a la fuente original de una afirmación.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "ref:xxx" |
| `name` | string | "Reference to ..." |
| `type` | string | "source_reference" |
| `source_type` | string | "file", "chunk", "document", "section" |
| `source_id` | string | ID de la fuente |
| `entity_id` | string | Entidad relacionada |
| `relevance` | float | Relevancia (0.0-1.0) |
| ... | ... | (propiedades base) |

#### **Diagram** (Diagrama)
Diagramas en documentación (TikZ, PNG, etc.).

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "diagram:arch" |
| `name` | string | "Arquitectura" |
| `type` | string | "diagram" |
| `format` | string | "tikz", "png", "svg" |
| `source_path` | string | Ruta del diagrama |
| `caption` | string | Pie de figura |
| ... | ... | (propiedades base) |

---

### 2.7 Entidades de Riesgos y Seguridad

#### **Risk** (Riesgo)
Riesgos técnicos identificados.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "risk:api-key-exposure" |
| `name` | string | "Exposición de API key" |
| `type` | string | "risk" |
| `severity` | string | "critical", "high", "medium", "low" |
| `description` | string | Descripción del riesgo |
| `affected_component` | string | Componente afectado |
| ... | ... | (propiedades base) |

#### **SecurityControl** (Control de Seguridad)
Medidas de seguridad implementadas.

| Propiedad | Tipo | Descripción |
|-----------|------|-------------|
| `id` | string | "control:rate-limiting" |
| `name` | string | "Rate Limiting" |
| `type` | string | "security_control" |
| `mitigates` | list[string] | Riesgos que mitiga |
| `implementation` | string | Cómo está implementado |
| ... | ... | (propiedades base) |

---

## 3. Relaciones del Modelo

### 3.1 Relaciones de Composición (Containment)

| Relación | Origen | Destino | Descripción |
|-----------|---------|--------|-------------|
| **CONTAINS** | Project | Module | El proyecto contiene módulos |
| **CONTAINS** | Module | File | El módulo contiene archivos |
| **CONTAINS** | Document | Section | El documento tiene secciones |
| **HAS_SECTION** | Document | Section | (equivalente a CONTAINS) |
| **HAS_CHUNK** | Section | Chunk | La sección tiene fragmentos |
| **HAS_METHOD** | Class | Method | La clase tiene métodos |

### 3.2 Relaciones de Definición

| Relación | Origen | Destino | Descripción |
|-----------|---------|--------|-------------|
| **DEFINES** | File | Class | El archivo define clases |
| **DEFINES** | File | Function | El archivo define funciones |
| **DEFINES** | Class | Method | La clase define métodos |

### 3.3 Relaciones de Uso

| Relación | Origen | Destino | Descripción |
|-----------|---------|--------|-------------|
| **USES** | Endpoint | RequestSchema | El endpoint usa request schema |
| **USES** | Endpoint | ResponseSchema | El endpoint retorna response schema |
| **USES** | Service | Queue | El servicio usa una cola |
| **USES** | Service | CacheStore | El servicio usa caché |
| **USES** | Service | ObjectStorageBucket | El servicio usa almacenamiento |
| **MENTIONS** | Chunk | Entity | El chunk menciona una entidad |
| **POINTS_TO** | SourceReference | File/Document/Chunk | La referencia apunta a fuente |

### 3.4 Relaciones de Dependencias

| Relación | Origen | Destino | Descripción |
|-----------|---------|--------|-------------|
| **DEPENDS_ON** | Service | Dependency | El servicio depende de algo |
| **DEPENDS_ON** | Module | Package | El módulo depende de paquete |

### 3.5 Relaciones de Validación y Soporte

| Relación | Origen | Destino | Descripción |
|-----------|---------|--------|-------------|
| **VALIDATES** | Test | Endpoint | El test valida un endpoint |
| **VALIDATES** | Test | Service | El test valida un servicio |
| **SUPPORTS** | Chunk | TechnicalDecision | El chunk soporta una decisión técnica |

### 3.6 Relaciones de Infraestructura

| Relación | Origen | Destino | Descripción |
|-----------|---------|--------|-------------|
| **EXPOSES_PORT** | DockerService | Port | El servicio expone un puerto |
| **CONFIGURES** | ConfigVariable | Service | La variable configura un servicio |

### 3.7 Relaciones de Seguridad

| Relación | Origen | Destino | Descripción |
|-----------|---------|--------|-------------|
| **MITIGATED_BY** | Risk | SecurityControl | El riesgo es mitigado por control |

---

## 4. Ejemplo de Grafo de Conocimiento (JSON)

```json
{
  "knowledge_units": [
    {
      "id": "project:documentador",
      "type": "project",
      "name": "documentador",
      "description": "Plataforma de estimaciones asistidas por IA y documentación técnica",
      "version": "0.2.0",
      "source_path": ".",
      "metadata": { "language": "python", "framework": "fastapi" }
    },
    {
      "id": "module:gateway",
      "type": "module",
      "name": "gateway",
      "description": "API Gateway para estimaciones",
      "source_path": "app/gateway"
    },
    {
      "id": "file:app/gateway/main.py",
      "type": "file",
      "name": "main.py",
      "path": "app/gateway/main.py",
      "language": "python",
      "extension": ".py",
      "sha256": "abc123..."
    },
    {
      "id": "endpoint:POST:/api/v1/estimate",
      "type": "endpoint",
      "name": "/api/v1/estimate",
      "method": "POST",
      "path": "/api/v1/estimate",
      "service": "gateway",
      "auth_required": false,
      "file_path": "app/gateway/main.py",
      "line_start": 139,
      "line_end": 168
    },
    {
      "id": "chunk:doc:README.md:1",
      "type": "chunk",
      "text": "## Arquitectura de microservicios...",
      "source_path": "README.md",
      "start_line": 5,
      "end_line": 20,
      "section_title": "Arquitectura de microservicios"
    }
  ],
  "relations": [
    { "subject": "project:documentador", "predicate": "CONTAINS", "object": "module:gateway" },
    { "subject": "module:gateway", "predicate": "CONTAINS", "object": "file:app/gateway/main.py" },
    { "subject": "file:app/gateway/main.py", "predicate": "DEFINES", "object": "endpoint:POST:/api/v1/estimate" },
    { "subject": "chunk:doc:README.md:1", "predicate": "MENTIONS", "object": "module:gateway" }
  ]
}
```

---

## 5. Mapeo a KAG/OpenSPG

### 5.1 KnowledgeUnit
Cada entidad del modelo se convierte en un `KnowledgeUnit` en KAG:
```python
KnowledgeUnit(
    id="endpoint:POST:/api/v1/estimate",
    type="endpoint",
    name="/api/v1/estimate",
    properties={
        "method": "POST",
        "path": "/api/v1/estimate",
        "service": "gateway",
        ...
    }
)
```

### 5.2 Chunk + Source Indexing
KAG permite **Knowledge and Chunk Mutual Indexing**:
- Cada `Chunk` se indexa con su texto y metadatos
- Se vincula a las entidades que menciona via relación `MENTIONS`
- Al recuperar un chunk, KAG puede "saltar" a las entidades relacionadas (multi-hop reasoning)

### 5.3 Outline y Summary
Para documentos largos (ej. LaTeX), KAG puede generar:
- `Outline`: Estructura jerárquica del documento
- `Summary`: Resumen por sección

### 5.4 AtomicQuery
Para consultas complejas, KAG descompone en `AtomicQuery`:
```
Query: "¿Cómo se comunican los servicios?"
↓
AtomicQuery 1: "Endpoints del gateway"
AtomicQuery 2: "URL de estimation-service"
AtomicQuery 3: "Configuración de httpx client"
```

---

## 6. Estrategia de Indexación

### 6.1 Para Código Python
1. **Análisis estático** (usando `ast` module de Python):
   - Extraer clases, funciones, métodos
   - Capturar líneas de inicio/fin
   - Identificar decoradores, type hints

2. **Mapeo a entidades**:
   - `File` → ruta del archivo
   - `Class` → clases encontradas
   - `Function` → funciones de nivel superior
   - `Method` → métodos de clase

3. **Extracción de endpoints FastAPI**:
   - Buscar decoradores `@app.get`, `@app.post`, etc.
   - Capturar ruta, método, función manejadora
   - Leer docstrings para descripción

### 6.2 Para Configuración
1. **Leer `.env.example` y `pyproject.toml`**:
   - Extraer variables de entorno
   - Clasificar como secretas o no
   - Identificar servicios que las usan

2. **Leer `docker-compose.yml`**:
   - Extraer servicios, imágenes, puertos
   - Identificar dependencias entre servicios
   - Mapear a `DockerService`, `Queue`, `CacheStore`, etc.

### 6.3 Para Documentación (Markdown/LaTeX)
1. **Dividir en secciones**:
   - Identificar encabezados (`#`, `##`, etc. en MD; `\section`, `\subsection` en LaTeX)
   - Crear entidades `Section`

2. **Chunking**:
   - Dividir por párrafos o bloques lógicos
   - Tamaño máximo: `DOC_CHUNK_MAX_CHARS` (2500)
   - Solapamiento: `DOC_CHUNK_OVERLAP_CHARS` (250)

3. **Preservar fuentes**:
   - `source_path`: ruta del documento
   - `start_line` / `end_line`: líneas exactas
   - `section_title`: sección contenedora

### 6.4 Para Tests
1. **Identificar archivos de test** (`tests/*.py`)
2. **Extraer nombres de funciones** (`test_*`)
3. **Analizar qué validan** (leer strings de assert, docstrings)
4. **Vincular a endpoints/servicios** validados

---

## 7. Resumen del Modelo

| Categoría | Entidades | Relaciones Clave |
|------------|-----------|-------------------|
| **Proyecto** | Project, Repository | CONTAINS |
| **Código** | Module, File, Class, Function, Method | DEFINES, CONTAINS |
| **API** | Endpoint, RequestSchema, ResponseSchema | USES |
| **Infraestructura** | DockerService, Queue, CacheStore, ObjectStorageBucket, ConfigVariable | EXPOSES_PORT, USES, CONFIGURES |
| **Dependencias** | Dependency, Package | DEPENDS_ON |
| **Calidad** | Test, Requirement | VALIDATES |
| **Documentación** | Document, Section, Chunk, SourceReference, Diagram, TechnicalDecision | HAS_SECTION, HAS_CHUNK, MENTIONS, SUPPORTS |
| **Seguridad** | Risk, SecurityControl | MITIGATED_BY |

---

## 8. Siguientes Pasos

1. ✅ FASE 0: Auditoría (COMPLETADA)
2. ⏳ FASE 1: Investigación (en progreso - sub-agente)
3. ✅ FASE 2: Arquitectura (COMPLETADA)
4. ✅ FASE 3: Modelo de Conocimiento (COMPLETADA - este documento)
5. ⏳ FASE 4: Variables de entorno
6. ⏳ FASE 5: Docker Compose
7. ⏳ FASE 6: Cliente KAG interno
8. ⏳ FASE 7-15: Implementación continua

---

> "El conocimiento no es solo datos; es la red de relaciones que da significado a esos datos." — Arquitecto Senior
