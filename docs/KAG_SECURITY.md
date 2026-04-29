# KAG_SECURITY.md — Seguridad para KAG/OpenSPG

> **Fecha:** 2026-04-28  
> **Arquitecto:** Arquitecto Senior de IA  
> **Propósito:** Guía de seguridad para la integración KAG

---

## 1. Principios de Seguridad para KAG

### 1.1 No Exponer KAG Directamente en Producción

**Riesgo:** KAG expone una API en el puerto 8887 que NO está diseñada para acceso público.

**Solución:**
- KAG corre en Docker interno (red `estimation-network`)
- Solo accesible desde el documentador (misma red Docker)
- Gateway actúa como **proxy seguro** para exponer endpoints controlados

```yaml
# docker-compose.kag.yml
kag-server:
  ports:
    - "8887:8887"  # SOLO para desarrollo local
    # En producción: comentar esta línea
```

**En producción:**
- Comentar el mapeo de puertos: `# - "8887:8887"`
- KAG solo accesible vía nombre de contenedor: `http://kag-server:8887`

---

## 2. Autenticación para Endpoints

### 2.1 Endpoints de Escritura (Requieren Auth)

| Endpoint | Método | Auth Requerida | Configuración |
|----------|---------|-------------------|-----------------|
| `/api/v1/kag/ingest` | POST | Opcional (configurable) | `KAG_AUTH_ENABLED` |
| `/api/v1/kag/reindex` | POST | **OBLIGATORIO** | Siempre requerido |
| `/api/v1/kag/generate-doc` | POST | Opcional | `KAG_AUTH_ENABLED` |

### 2.2 Endpoints de Lectura (Públicos o con Rate Limiting)

| Endpoint | Método | Protección |
|----------|---------|-------------|
| `/api/v1/kag/health` | GET | Rate limiting (compartido con gateway) |
| `/api/v1/kag/query` | POST | Rate limiting + validación de input |
| `/api/v1/kag/jobs/{job_id}` | GET | Ninguna (o auth si es sensible) |
| `/api/v1/kag/sources/{source_id}` | GET | Ninguna |

### 2.3 Implementación de Auth (Placeholder)

```python
# app/knowledge/routers/knowledge.py
# TODO: Implementar auth similar a app/shared/security.py

async def verify_kag_auth(
    x_kag_api_key: str | None = Header(alias="x-kag-api-key"),
) -> str:
    """Verifica API key para operaciones de escritura."""
    settings = get_settings()
    
    if not settings.KAG_AUTH_ENABLED:
        return "disabled"
    
    if not x_kag_api_key:
        raise HTTPException(401, "API key required")
    
    if not hmac.compare_digest(x_kag_api_key, settings.KAG_API_KEY):
        raise HTTPException(401, "Invalid API key")
    
    return x_kag_api_key
```

---

## 3. Validación de Input

### 3.1 Lista Blanca de Extensiones

**Configuración:** `DOC_ALLOWED_EXTENSIONS`

```python
# app/knowledge/services/ingestion_service.py
def _should_include_file(self, file_path: Path) -> bool:
    allowed = self._get_allowed_extensions()  # [".py", ".md", ...]
    return file_path.suffix in allowed
```

**Extensiones permitidas por defecto:**
- Código: `.py`, `.js`, `.ts`, `.tsx`
- Configuración: `.yml`, `.yaml`, `.toml`, `.json`
- Documentación: `.md`, `.txt`, `.tex`, `.html`
- Otros: `.css`, `.pdf`, `.doc`, `.docx`

### 3.2 Lista Negra de Directorios

**Configuración:** `DOC_EXCLUDED_DIRS`

```python
# Directorios excluidos por defecto:
EXCLUDED = ".git,.venv,venv,__pycache__,node_modules,.mypy_cache,.pytest_cache,tests"
```

### 3.3 Sanitización de Rutas (Path Traversal)

```python
# app/knowledge/services/source_resolver.py
def validate_path(self, path: Path) -> bool:
    """Check for path traversal attempts."""
    path_str = str(path)
    
    # Detectar intentos de path traversal
    if ".." in path_str or "~" in path_str:
        return False
    
    # Verificar que está dentro del proyecto
    root = Path(self.settings.DOC_SOURCE_ROOT).resolve()
    resolved = path.resolve()
    
    if not str(resolved).startswith(str(root)):
        return False  # ¡Intento de salir del proyecto!
    
    return True
```

### 3.4 Límite de Tamaño por Documento

**Recomendación:** Implementar límite de 10MB por archivo.

```python
# En ingestion_service.py
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB

def _read_file_content(self, file_path: Path) -> str | None:
    if file_path.stat().st_size > MAX_FILE_SIZE:
        log.warning("file_too_large", file=str(file_path), size=file_path.stat().st_size)
        return None
    # ... leer archivo
```

---

## 4. No Loguear Secretos

### 4.1 Enmascaramiento en KAGClient

```python
# app/knowledge/clients/kag_client.py
def _get_auth_headers(self) -> dict[str, str]:
    headers = {}
    
    if self.settings.KAG_USERNAME and self.settings.KAG_PASSWORD:
        import base64
        credentials = f"{self.settings.KAG_USERNAME}:{self.settings.KAG_PASSWORD}"
        encoded = base64.b64encode(credentials.encode()).decode()
        headers["Authorization"] = f"Basic {encoded}"
        
        # NO loguear credenciales
        log.info("kag_auth_header_set")  # Sin credenciales
    
    return headers
```

### 4.2 Usar `mask_sensitive_data()` de `app/shared/security.py`

```python
from app.shared.security import mask_sensitive_data

# Ejemplo de uso en logs:
log.info(
    "kag_credentials_loaded",
    username=settings.KAG_USERNAME,
    password=mask_sensitive_data(settings.KAG_PASSWORD),  # Solo últimos 4 chars
)
```

---

## 5. Timeouts Obligatorios

### 5.1 Timeout en KAGClient

```python
# app/knowledge/clients/kag_client.py
def _get_timeout() -> httpx.Timeout:
    settings = get_settings()
    return httpx.Timeout(
        connect=settings.KAG_TIMEOUT_SECONDS,  # 60s por defecto
        read=settings.KAG_TIMEOUT_SECONDS,
        write=settings.KAG_TIMEOUT_SECONDS,
        pool=settings.KAG_TIMEOUT_SECONDS,
    )
```

### 5.2 Valores Recomendados

| Entorno | Timeout | Justificación |
|---------|---------|-----------------|
| Desarrollo | 60s | Tiempo suficiente para debug |
| Producción | 30s | Evitar bloqueos largos |
| Crítico | 10s | Endpoints rápidos |

---

## 6. Rate Limiting

### 6.1 Reutilizar `app/shared/security.py`

Los endpoints KAG usan el **mismo rate limiter** que el gateway:

```python
# app/gateway/main.py (ya implementado)
@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    # Excluir health y metrics
    if request.url.path in ["/health", "/metrics", "/docs", "/redoc"]:
        return await call_next(request)
    
    await _rate_limiter.check_rate_limit(request)
    # ...
```

### 6.2 Rate Limits Recomendados para KAG

| Endpoint | Límite por Minuto | Límite por Hora |
|----------|----------------------|-------------------|
| `/api/v1/kag/query` | 10 | 100 |
| `/api/v1/kag/generate-doc` | 5 | 50 |
| `/api/v1/kag/ingest` | 3 | 30 |
| `/api/v1/kag/reindex` | 1 | 10 |

---

## 7. Separación entre Endpoint Público y Servicio Interno

### 7.1 Arquitectura de Seguridad

```
┌─────────────────────────────────────────────────────────┐
│   USUARIO / API PÚBLICA                      │
└──────────────────────┬──────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────┐
│   API GATEWAY (puerto 8000)                       │
│   - Rate Limiting                                    │
│   - CORS                                              │
│   - Auth opcional (x-kag-api-key)                    │
│   - Proxy hacia knowledge service                     │
└──────────────┬──────────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────────┐
│   KNOWLEDGE SERVICE (interno)                        │
│   - Validación de input                               │
│   - Sanitización de rutas                            │
│   - Llamadas a KAGClient                           │
└──────────────┬──────────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────────┐
│   KAG / OpenSPG (puerto 8887 - SOLO INTERNO)       │
│   - NO expuesto a internet                            │
│   - Solo accesible vía Docker network                  │
└─────────────────────────────────────────────────────────┘
```

### 7.2 Configuración de Red Docker

```yaml
# docker-compose.kag.yml
services:
  kag-server:
    networks:
      - estimation-network  # MISMA red que documentador
    ports:
      - "8887:8887"  # SOLO para desarrollo
```

---

## 8. Modo Read-Only para Consultas

### 8.1 Configuración

**Opción 1: Variable de entorno**
```bash
KAG_MODE=readonly  # Solo permite GET /query, GET /health
```

**Opción 2: Sin RabbitMQ**
```bash
KAG_INDEXING_ENABLED=false  # Deshabilita ingesta/indexación
```

### 8.2 Implementación (Placeholder)

```python
# app/knowledge/routers/knowledge.py
@router.post("/query")
async def query_knowledge(request: QueryRequest):
    # Siempre permitido (modo read-only)
    return await retrieval_service.retrieve(...)

@router.post("/ingest")
async def ingest_documents(...):
    settings = get_settings()
    
    if settings.KAG_MODE == "readonly":
        raise HTTPException(403, "Ingestion disabled in read-only mode")
    
    # Proceder con ingesta
```

---

## 9. Reindexación Protegida por Autenticación

### 9.1 Endpoint de Reindexación

```python
@router.post("/reindex", status_code=202)
async def reindex_all(
    request: ReindexRequest,
    _auth: str | None = Depends(verify_kag_auth),  # OBLIGATORIO
):
    """
    Force reindexing of all documents.
    
    REQUIRES authentication.
    """
    if not _auth:
        raise HTTPException(401, "Authentication required for reindexing")
    
    # Proceder con reindexación
```

### 9.2 Recomendación

**Siempre requerir auth para reindexación**, incluso en desarrollo:
- Es una operación costosa (CPU, red, KAG)
- Puede sobrecargar el sistema si se abusa
- Requiere permisos administrativos

---

## 10. MinIO con Bucket Privado

### 10.1 Configuración de MinIO

```bash
# .env.example
MINIO_ROOT_USER=minioadmin
MINIO_ROOT_PASSWORD=changeme-strong-password  # ¡CAMBIAR EN PRODUCCIÓN!

# El bucket se crea automáticamente como privado:
mc anonymous set none local/atlas-documentacion
```

### 10.2 Acceso a Documentos Originales

```python
# app/knowledge/services/ingestion_service.py
async def _upload_to_minio(self, file_path: Path, content: str) -> None:
    """Upload original file to MinIO (private bucket)."""
    # Usar boto3 o minio-py con credenciales
    # El bucket es PRIVADO por defecto (no acceso público)
    pass
```

---

## 11. Preparar Despliegue Corporativo

### 11.1 NO Exponer Servicios Internos

| Servicio | Puerto | Exponer en Producción |
|-----------|---------|----------------------|
| Redis | 6379 | ❌ NO |
| RabbitMQ | 5672 | ❌ NO |
| RabbitMQ Management | 15672 | ❌ NO |
| MinIO API | 9000 | ❌ NO |
| MinIO Console | 9001 | ❌ NO (o con auth fuerte) |
| KAG | 8887 | ❌ NO |
| **Gateway** | **8000** | ✅ **SÍ** (único punto de entrada) |

### 11.2 Configuración de Firewall

```bash
# Solo exponer puerto 8000 (gateway)
ufw allow 8000/tcp
ufw deny 6379/tcp   # Redis
ufw deny 5672/tcp   # RabbitMQ
ufw deny 9000/tcp   # MinIO
ufw deny 8887/tcp   # KAG
```

### 11.3 HTTPS/TLS en Gateway

```python
# En producción, usar proxy inverso (NGINX) con TLS:
# nginx.conf:
# server {
#     listen 443 ssl;
#     ssl_certificate /path/to/cert.pem;
#     ssl_certificate_key /path/to/key.pem;
#     
#     location / {
#         proxy_pass http://gateway:8000;
#     }
# }
```

---

## 12. Checklist de Seguridad

### ✅ Antes de Desplegar a Producción

- [ ] Cambiar `KAG_PASSWORD` de "openspg@kag" a algo fuerte
- [ ] Cambiar `MINIO_ROOT_PASSWORD` a algo fuerte
- [ ] Cambiar `RABBITMQ_PASSWORD` a algo fuerte
- [ ] Cambiar `REDIS_PASSWORD` a algo fuerte
- [ ] Comentar mapeos de puertos en `docker-compose.kag.yml` (excepto para debug)
- [ ] Verificar que `INTERNAL_API_KEY` sea segura
- [ ] Habilitar autenticación para reindexación
- [ ] Configurar rate limiting para endpoints KAG
- [ ] NO exponer Redis/RabbitMQ/MinIO/KAG a internet
- [ ] Usar HTTPS en gateway (via proxy inverso)
- [ ] Verificar que MinIO bucket sea privado
- [ ] Revisar logs para asegurar que NO hay secretos expuestos

---

## 13. Resumen de Medidas de Seguridad

| Medida | Implementado | Ubicación |
|--------|--------------|------------|
| **Rate Limiting** | ✅ | Reutiliza `app/shared/security.py` |
| **CORS** | ✅ | Configurado en gateway |
| **Auth Interna** | ⏳ | TODO en `knowledge.py` |
| **Path Traversal** | ✅ | `source_resolver.py` |
| **Límite de Tamaño** | ⏳ | TODO en `ingestion_service.py` |
| **Timeouts** | ✅ | `kag_client.py` |
| **No Loguear Secretos** | ✅ | Uso de `mask_sensitive_data()` |
| **MinIO Privado** | ✅ | `minio-init` configure automáticamente |
| **KAG Solo Interno** | ✅ | Red Docker compartida |
| **HTTPS/TLS** | ⏳ | Configurar en proxy inverso |

---

> "La seguridad no es un producto, es un proceso. Y en sistemas con IA, es el doble de crítica." — Arquitecto Senior
