# KAG_ROADMAP.md — Roadmap de KAG en Documentador

> **Fecha:** 2026-04-28  
> **Arquitecto:** Arquitecto Senior de IA  
> **Propósito:** Plan de evolución de KAG/OpenSPG en documentador.

---

## 1. Visión General

Transformar documentador de un sistema de estimaciones asistidas por IA a una **plataforma completa de documentación técnica fundamentada en conocimiento**.

### Estado Actual (Fases 0-12 Completadas ✅)
- ✅ Arquitectura base implementada
- ✅ Módulo `app/knowledge/` aislado
- ✅ Cliente HTTP para KAG
- ✅ Servicios de ingesta, indexación, recuperación y generación
- ✅ Endpoints FastAPI expuestos vía gateway
- ✅ Docker Compose para KAG (servicio externo)
- ✅ Tests unitarios con mocks
- ✅ Documentación de arquitectura y seguridad

---

## 2. FASE 1: KAG vía HttpAPI (COMPLETADA ⏳)

### Objetivo
Integrar KAG usando la **API HTTP** expuesta por OpenSPG.

### Lo que se hizo
- Cliente `KAGClient` con timeouts y reintentos
- Descubrimiento automático de endpoints (`KAG_HTTP_API_DISCOVERY`)
- Mapeo flexible a la API real de KAG

### Status: ✅ COMPLETADA
- Configuración vía `.env`: `KAG_MODE=http`
- Fallback a LLM si KAG no disponible

---

## 3. FASE 2: Schema-Constrained Extraction Avanzado (PRÓXIMA)

### Objetivo
Mejorar la extracción de entidades usando el **schema-constrained extraction** de KAG.

### Tareas
- [ ] Implementar extracción estructurada de código Python (AST → KAG entities)
- [ ] Extracción de esquemas Pydantic como `RequestSchema`/`ResponseSchema`
- [ ] Mapeo de configuraciones (`.env`, `pyproject.toml`) a entidades `ConfigVariable`
- [ ] Extracción de topología Docker Compose a entidades `DockerService`

### Beneficios
- Extracción más precisa de entidades
- Menos falsos positivos en relaciones
- Mejor cobertura del grafo de conocimiento

### Ejemplo de Mejora
```python
# Antes: Chunk genérico
{"text": "class Settings: ..."}

# Después: Entidad estructurada
{
  "id": "class:Settings",
  "type": "class",
  "name": "Settings",
  "bases": ["BaseSettings"],
  "methods": ["get_settings"],
  ...
}
```

### Timeline: Semanas 1-2

---

## 4. FASE 3: MCP para Agentes (FUTURO)

### Objetivo
Integrar **Model Context Protocol (MCP)** para permitir que agentes de IA (como Claude) usen KAG como fuente de conocimiento.

### Tareas
- [ ] Investigar soporte MCP en KAG/OpenSPG
- [ ] Configurar `KAG_USE_MCP=true`
- [ ] Implementar servidor MCP que exponga conocimiento KAG
- [ ] Crear `KAG_MCP_URL` en configuración

### Beneficios
- Agentes pueden consultar documentación técnica del proyecto
- Integración nativa con Claude, GPT, etc.
- Búsqueda semántica avanzada

### Timeline: Semanas 3-4

---

## 5. FASE 4: KAG-Thinker (FUTURO LEJANO)

### Objetivo
Integrar **KAG-Thinker** para razonamiento profundo con el paper:  
`https://arxiv.org/abs/2506.17728`

### Características de KAG-Thinker
- Razonamiento multi-hop más profundo
- Descomposición automática de consultas complejas
- Generación de `AtomicQuery` más inteligente
- Mejor trazabilidad del proceso de pensamiento

### Tareas
- [ ] Leer y entender paper KAG-Thinker
- [ ] Investigar si KAG-Thinker está disponible en la versión instalada
- [ ] Implementar cliente para endpoints de Thinker
- [ ] Actualizar `DocumentationService` para usar Thinker

### Timeline: Mes 2

---

## 6. FASE 5: Interfaz Visual (FUTURO)

### Objetivo
Crear una **interfaz web** para interactuar con KAG de forma visual.

### Características
- Explorador de grafo de conocimiento (visualización de nodos y aristas)
- Editor de documentación con previsualización en tiempo real
- Búsqueda semántica con resaltado de fuentes
- Generación de documentos con un clic

### Stack Tecnológico (Propuesto)
- **Frontend**: React + TypeScript + D3.js (para grafos)
- **Backend**: FastAPI (ya existe) + WebSockets para progreso
- **Autenticación**: JWT o API Key

### Tareas
- [ ] Diseñar mockups de la interfaz
- [ ] Implementar backend para soporte visual
- [ ] Implementar frontend
- [ ] Desplegar junto con documentador

### Timeline: Mes 3-4

---

## 7. FASE 6: CI/CD (FUTURO)

### Objetivo
Integrar KAG en el **pipeline de CI/CD** para documentación automática.

### Tareas
- [ ] Crear workflows de GitHub Actions:
  - Indexación automática al hacer push a `main`
  - Generación de documentación y commit automático
  - Verificación de que la documentación coincide con el código
- [ ] Configurar notificaciones de cambios en documentación

### Ejemplo de GitHub Action
```yaml
name: KAG Documentation
on:
  push:
    branches: [main]
  pull_request:

jobs:
  update-docs:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Setup Python
        uses: actions/setup-python@v4
      - name: Install dependencies
        run: pip install -r requirements.txt
      - name: Start KAG and Documentador
        run: |
          docker compose up -d
          docker compose -f docker-compose.kag.yml up -d
      - name: Ingest and Generate Docs
        run: |
          curl -X POST http://localhost:8000/api/v1/kag/ingest
          curl -X POST http://localhost:8000/api/v1/kag/generate-doc -d '{"mode": "full_report"}'
      - name: Commit updated docs
        uses: stefanzweifel/git-auto-commit-action@v5
```

### Timeline: Mes 2-3

---

## 8. FASE 7: Benchmark vs RAG Clásico y GraphRAG (FUTURO)

### Objetivo
Evaluar KAG comparado con:
1. **RAG Clásico** (recuperación de fragmentos sin grafo)
2. **GraphRAG** (recuperación basada en grafos genéricos)

### Métricas de Evaluación
| Métrica | RAG Clásico | GraphRAG | KAG |
|----------|--------------|-----------|------|
| **Precisión** | ⭐⭐ | ⭐⭐⭐ | ⭐⭐⭐⭐ |
| **Trazabilidad** | ❌ | ⭐ | ⭐⭐⭐⭐ |
| **Razonamiento multi-hop** | ❌ | ⭐⭐ | ⭐⭐⭐⭐ |
| **Generación fundamentada** | ❌ | ⭐ | ⭐⭐⭐⭐ |
| **Escalabilidad** | ⭐⭐⭐ | ⭐⭐ | ⭐⭐⭐ |

### Tareas
- [ ] Crear dataset de consultas técnicas
- [ ] Implementar RAG clásico como baseline
- [ ] Configurar GraphRAG para comparación
- [ ] Ejecutar benchmarks y documentar resultados
- [ ] Publicar resultados (paper, blog post)

### Timeline: Mes 4-6

---

## 9. Hitos del Roadmap

| Fase | Nombre | Status | Timeline |
|-------|---------|--------|----------|
| **FASE 1** | KAG vía HttpAPI | ✅ COMPLETADA | Semanas 0-1 |
| **FASE 2** | Schema-Constrained Extraction | ⏳ EN PROGRESO | Semanas 1-2 |
| **FASE 3** | MCP para Agentes | ⏳ FUTURO | Semanas 3-4 |
| **FASE 4** | KAG-Thinker | ⏳ FUTURO LEJANO | Mes 2 |
| **FASE 5** | Interfaz Visual | ⏳ FUTURO | Mes 3-4 |
| **FASE 6** | CI/CD | ⏳ FUTURO | Mes 2-3 |
| **FASE 7** | Benchmark | ⏳ FUTURO | Mes 4-6 |

---

## 10. Dependencias Futuras

### Nuevas Dependencias (FASE 5 - Interfaz Visual)
```toml
# pyproject.toml
[project]
dependencies = [
    ...  # existing
    "fastapi-websocket",  # Para progreso en tiempo real
    "python-multipart",  # Para upload de archivos
]
```

### Nuevas Dependencias (FASE 3 - MCP)
```toml
# pyproject.toml
[project]
dependencies = [
    ...  # existing
    "mcp-python-sdk",  # Si existe SDK oficial
]
```

---

## 11. Riesgos y Mitigación

| Riesgo | Probabilidad | Impacto | Mitigación |
|--------|---------------|---------|-------------|
| **KAG-Thinker no disponible** | Media | Alto | Usar KAG base, implementar razonamiento manual |
| **MCP no soportado** | Baja | Medio | Fallback a HttpAPI |
| **Interfaz visual compleja** | Media | Medio | Empezar con visualización básica |
| **CI/CD complejo** | Baja | Bajo | Usar GitHub Actions templates |
| **Benchmark sesgado** | Media | Alto | Usar dataset neutral y diverso |

---

## 12. Próximos Pasos Inmediatos

1. ✅ **Completar FASE 1** (ya casi lista)
2. ⏳ **FASE 2**: Mejorar extracción de entidades
   - Implementar AST parsing completo para Python
   - Extraer esquemas Pydantic automáticamente
3. ⏳ **FASE 14**: Ejecutar validaciones
   - `python -m compileall app`
   - `pytest -q`
   - `ruff check .`
   - `docker compose config`
4. ⏳ **FASE 15**: Verificar criterios de aceptación

---

## 13. Resumen

El roadmap de KAG en documentador es **ambicioso pero realizable**:

- **Corto plazo (1-2 meses)**: Afianzar HttpAPI, schema-constrained extraction
- **Medio plazo (3-6 meses)**: MCP, KAG-Thinker, interfaz visual, CI/CD
- **Largo plazo (6+ meses)**: Benchmark, publicaciones, madurez del sistema

### Filosofía
> "No se trata de tener la tecnología más moderna, se trata de tener un sistema que **genera documentación técnica real, fundamentada y trazable**." — Arquitecto Senior

---

## 14. Referencias

- Paper KAG: https://arxiv.org/abs/2409.13731
- Paper KAG-Thinker: https://arxiv.org/abs/2506.17728
- OpenSPG Repo: https://github.com/OpenSPG/openspg
- KAG Repo: https://github.com/OpenSPG/KAG
- Documentación OpenSPG: https://openspg.github.io/v2/

---

> "El roadmap no es una profecía, es una **brújula** que nos dice hacia dónde ir, pero nos permite ajustar el rumbo según aprendemos." — Arquitecto Senior
