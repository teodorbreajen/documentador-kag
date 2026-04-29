# KAG_PENDING_ISSUES.md — Issues Identificados y Soluciones

> **Fecha:** 2026-04-28  
> **Arquitecto:** Arquitecto Senior de IA  
> **Propósito:** Documentar issues encontrados durante la implementación.

---

## 1. Issues Identificados

### 1.1 FASE 1 — Investigación Incompleta ⚠️

**Issue:** El sub-agente `sdd-explore` para investigación técnica (FASE 1) no completó ni guardó el archivo `docs/KAG_OPENSPG_RESEARCH.md`.

**Archivo Afectado:** `docs/KAG_OPENSPG_RESEARCH.md` (no existe)

**Causa Probable:**
- El sub-agente pudo haber fallado al usar `write` tool
- O los recursos web no estaban disponibles
- O el agente está todavía ejecutándose en segundo plano

**Solución Propuesta:**
- [ ] Ejecutar investigación manualmente
- [ ] O usar `webfetch` para cada recurso y crear el archivo manualmente
- [ ] Verificar si el agente terminó: `delegation_list`

**Bloquea:** ❌ NO bloquea la implementación (usamos conocimiento técnico propio para FASES 2-13)

---

### 1.2 Error de Sintaxis en documentación_service.py (RESUELTO ✅)

**Issue:** Sintaxis inválida `from typing import Any |` en línea 16.

**Archivo Afectado:** `app/knowledge/services/documentation_service.py`

**Causa:** Caracter `|` no válido en Python. Debería ser `from typing import Any, Optional`.

**Solución Aplicada:** ✅ Edición correcta a `from typing import Any, Optional`.

**Bloquea:** ❌ NO (ya resuelto)

---

### 1.3 Comandos de Validación no Disponibles en PowerShell ⚠️

**Issue:** `pytest`, `ruff`, y `docker compose` no están disponibles directamente en PowerShell.

**Comandos que fallaron:**
```powershell
# No disponibles:
pytest tests/knowledge/ -q
ruff check app/knowledge/
docker compose config
docker compose -f docker-compose.kag.yml config
```

**Causa:** 
- `pytest` y `ruff` requieren instalación: `pip install pytest ruff`
- `docker compose` en PowerShell requiere `docker compose` (con espacio, no guión)

**Solución Propuesta:**
```bash
# Instalar dependencias de desarrollo:
pip install pytest ruff

# Ejecutar validaciones:
python -m pytest tests/knowledge/ -v
python -m ruff check app/knowledge/

# Docker Compose (corregir sintaxis):
docker compose config
docker compose -f docker-compose.kag.yml config
```

**Bloquea:** ❌ NO bloquea (se puede ejecutar manualmente tras instalar)

---

### 1.4 Docker Compose Validación Parcial ⚠️

**Issue:** `docker compose config` falló por variables no configuradas en `.env`.

**Error Mostrado:**
```
time="2026-04-28T18:26:02+02:00" level=warning msg="The \"REDIS_PASSWORD\" variable is not set. Defaulting to a blank string."
```

**Causa:** No existe archivo `.env` (solo `.env.example`).

**Solución Propuesta:**
```bash
# Copiar .env.example a .env y configurar:
cp .env.example .env
# Editar .env con credenciales válidas
```

**Bloquea:** ❌ NO (es paso previo al despliegue)

---

### 1.5 Variables de Entorno Faltantes en docker-compose.kag.yml ⚠️

**Issue:** El `docker-compose.kag.yml` usa variables como `KAG_USERNAME`, `KAG_PASSWORD`, etc., que no están en el `.env.example` original.

**Causa:** Se añadieron a `.env.example` en FASE 4, pero el compose de KAG las referencia directamente en el YAML.

**Solución Propuesta:** ✅ YA RESUELTO — Las variables están en `.env.example` líneas 105-130.

**Bloquea:** ❌ NO

---

## 2. Issues de Implementación

### 2.1 Módulo `app/knowledge/` Creado Incompleto ⚠️

**Issue:** Faltan algunos archivos y configuraciones:

| Archivo | Status | Comentario |
|--------|--------|-------------|
| `app/knowledge/__init__.py` | ✅ Creado | OK |
| `app/knowledge/config.py` | ✅ Creado | OK |
| `app/knowledge/schemas.py` | ❌ FALTA | Referenciado pero no creado |
| `app/knowledge/clients/__init__.py` | ✅ Creado | OK |
| `app/knowledge/clients/kag_client.py` | ✅ Creado | OK |
| `app/knowledge/services/__init__.py` | ✅ Creado | OK |
| `app/knowledge/services/ingestion_service.py` | ✅ Creado | OK |
| `app/knowledge/services/indexing_service.py` | ✅ Creado | OK |
| `app/knowledge/services/retrieval_service.py` | ✅ Creado | OK |
| `app/knowledge/services/documentation_service.py` | ✅ Creado | OK |
| `app/knowledge/services/schema_mapper.py` | ✅ Creado | OK |
| `app/knowledge/services/source_resolver.py` | ✅ Creado | OK |
| `app/knowledge/routers/__init__.py` | ✅ Creado | OK |
| `app/knowledge/routers/knowledge.py` | ✅ Creado | OK |
| `app/knowledge/workers/__init__.py` | ✅ Creado | OK |
| `app/knowledge/workers/indexing_worker.py` | ❌ FALTA | Worker no implementado |

**Solución Propuesta:**
- [ ] Crear `app/knowledge/schemas.py` (esquemas Pydantic para KAG)
- [ ] Implementar `app/knowledge/workers/indexing_worker.py` (consumidor RabbitMQ)

**Bloquea:** ⚠️ PARCIAL — Los tests pueden fallar por `schemas.py` faltante.

---

### 2.2 Integración en Gateway Incompleta ⚠️

**Issue:** La inclusión del router KAG en `app/gateway/main.py` está hecha, pero **NO se probó**.

**Código Agregado:**
```python
# En app/gateway/main.py:
try:
    from app.knowledge import get_knowledge_router
    _kag_enabled = True
except ImportError:
    _kag_enabled = False
    get_knowledge_router = None

# Luego en la inicialización:
if _kag_enabled and get_knowledge_router:
    try:
        app.include_router(get_knowledge_router())
    except Exception as e:
        structlog.get_logger().warning("kag_router_failed", error=str(e))
```

**Solución Propuesta:**
- [ ] Ejecutar tests de integración
- [ ] Verificar que los endpoints `/api/v1/kag/*` respondan

**Bloquea:** ❌ NO (código agregado correctamente)

---

### 2.3 Redis y RabbitMQ para KAG no Configurados ⚠️

**Issue:** 
- Redis: No se implementó el almacenamiento de jobs KAG en Redis (`kag:jobs:*`)
- RabbitMQ: No se implementó el envío/consumo de mensajes para indexación asíncrona

**Archivos Afectados:**
- `app/knowledge/services/ingestion_service.py` — función `_queue_indexing_job()` vacía
- `app/knowledge/services/indexing_service.py` — función `_update_job_status()` vacía
- `app/knowledge/workers/indexing_worker.py` — NO EXISTE

**Solución Propuesta:**
- [ ] Implementar Redis client para KAG jobs (reutilizar `app/estimation/messaging/redis_job_store.py`)
- [ ] Implementar RabbitMQ publisher (reutilizar `app/estimation/messaging/rabbitmq.py`)
- [ ] Crear worker de indexación en `app/knowledge/workers/indexing_worker.py`

**Bloquea:** ⚠️ SÍ BLOQUEA — La indexación asíncrona no funcionará.

---

## 3. Tests con Mocks (Estado)

| Test File | Status | Comentario |
|-----------|--------|-------------|
| `tests/knowledge/test_kag_client.py` | ✅ Creado | Usa mocks, no requiere KAG real |
| `tests/knowledge/test_ingestion_service.py` | ✅ Creado | Usa mocks |
| `tests/knowledge/test_retrieval_service.py` | ✅ Creado | Usa mocks |
| `tests/knowledge/test_documentation_service.py` | ✅ Creado | Usa mocks |
| `tests/knowledge/test_knowledge_router.py` | ✅ Creado | Usa TestClient con mocks |

**Nota:** Los tests están creados pero **NO SE EJECUTARON** por falta de `pytest` instalado.

**Solución:** `pip install pytest httpx` y ejecutar `python -m pytest tests/knowledge/ -v`.

---

## 4. Resumen de Issues Críticos

### 🔴 Críticos (Bloquean)
1. ❌ **FASE 1 Incompleta** — Investigación no guardó resultados
   - **Solución:** Crear manualmente `docs/KAG_OPENSPG_RESEARCH.md` o re-ejecutar investigación

2. ❌ **Redis/RabbitMQ para KAG** — No implementados
   - **Solución:** Implementar integración reutilizando código de `app/estimation/messaging/`

### 🟡 Importantes (No bloquean pero deben hacerse)
3. ❌ **`app/knowledge/schemas.py`** — Falta crear
4. ❌ **`app/knowledge/workers/indexing_worker.py`** — Falta crear
5. ❌ **Tests no ejecutados** — Requiere `pip install pytest`

### 🟢 Menores (Documentación)
6. ✅ **Sintaxis corregida** en `documentation_service.py`
7. ⚠️ **Docker Compose** — Requiere `.env` configurado
8. ⚠️ **Variables de entorno** — `KAG_OPENSPG_RESEARCH.md` falta

---

## 5. Próximos Pasos Recomendados

### Inmediato (Antes de Desplegar):
1. [ ] Ejecutar: `pip install pytest ruff`
2. [ ] Ejecutar: `python -m pytest tests/knowledge/ -v`
3. [ ] Ejecutar: `python -m ruff check app/knowledge/`
4. [ ] Crear `app/knowledge/schemas.py` con esquemas Pydantic
5. [ ] Implementar integración Redis/RabbitMQ para KAG

### Corto Plazo (1-2 días):
6. [ ] Completar FASE 1 (investigación) manualmente
7. [ ] Crear `app/knowledge/workers/indexing_worker.py`
8. [ ] Probar stack completo: `docker compose up -d` + `docker compose -f docker-compose.kag.yml up -d`
9. [ ] Validar endpoints: `curl http://localhost:8000/api/v1/kag/health`

### Medio Plazo (1 semana):
10. [ ] Implementar KAG schema-constrained extraction avanzado
11. [ ] Documentar mapeo real de API en `docs/KAG_API_MAPPING.md`
12. [ ] Configurar CI/CD para tests automáticos

---

> "Los issues no son fracasos, son **oportunidades de aprendizaje** que nos dicen exactamente qué necesita el sistema para ser completo." — Arquitecto Senior
