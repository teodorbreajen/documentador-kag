# KAG_OPERATIONS.md — Guía de Operaciones KAG

> **Fecha:** 2026-04-28  
> **Arquitecto:** Arquitecto Senior de IA  
> **Propósito:** Guía operativa para mantenimiento y despliegue de KAG/OpenSPG.

---

## 1. Comandos de Operación Diaria

### 1.1 Levantar Servicios#

```bash
# Stack principal (gateway, estimation, redis, rabbitmq, minio)
docker compose up -d

# KAG/OpenSPG (servicio separado)
docker compose -f docker-compose.kag.yml up -d

# Verificar que todo esté corriendo
docker compose ps
docker compose -f docker-compose.kag.yml ps
```

### 1.2 Detener Servicios#

```bash
# Detener KAG
docker compose -f docker-compose.kag.yml down

# Detener todo
docker compose down
```

### 1.3 Ver Logs#

```bash
# Logs del servidor KAG
docker compose -f docker-compose.kag.yml logs -f kag-server

# Logs de Neo4j
docker compose -f docker-compose.kag.yml logs -f kag-neo4j

# Logs de MySQL
docker compose -f docker-compose.kag.yml logs -f kag-mysql

# Logs del gateway (para ver endpoints KAG)
docker compose logs -f api-gateway
```

---

## 2. Healthchecks

### 2.1 Endpoint de Health Check#

```bash
# Health de KAG via localhost (desarrollo)
curl http://localhost:8887/health

# Health via API Gateway
curl http://localhost:8000/api/v1/kag/health

# Respuesta esperada:
# {"status": "healthy", "service": "kag", ...}
```

### 2.2 Health Check Programático#

```python
# Usando Python
import httpx
response = httpx.get("http://localhost:8887/health")
if response.status_code == 200:
    print("KAG is healthy")
```

### 2.3 Health Check en Docker#

```bash
# Verificar salud desde dentro de la red Docker
docker exec api-gateway curl -s http://kag-server:8887/health
```

---

## 3. Logs Estructurados

### 3.1 Formato de Logs#

Los logs usan **structlog** y se configuran vía `LOG_LEVEL`:

```bash
# En .env
LOG_LEVEL=DEBUG   # Desarrollo (legible humano)
LOG_LEVEL=INFO    # Producción (JSON estructurado)
```

### 3.2 Campos Clave en Logs#

| Campo | Descripción |
|--------|-------------|
| `event` | Nombre del evento (ej. `kag_ingestion_started`) |
| `request_id` | ID de trazabilidad |
| `correlation_id` | ID de correlación entre servicios |
| `service` | "api-gateway", "kag", etc. |
| `status` | "healthy", "degraded", etc. |

### 3.3 Ejemplo de Log (JSON en producción)#

```json
{
  "event": "kag_query_completed",
  "request_id": "abc-123",
  "correlation_id": "xyz-789",
  "service": "kag",
  "query": "What endpoints exist?",
  "sources_count": 3,
  "level": "info",
  "timestamp": "2026-04-28T18:30:00Z"
}
```

---

## 4. Reindexación

### 4.1 Reindexación Manual#

```bash
# Forzar reindexación completa
curl -X POST http://localhost:8000/api/v1/kag/reindex \
  -H "Content-Type: application/json" \
  -d '{"force": true}'

# Respuesta:
# {"status": "reindexing", "files_processed": 15, ...}
```

### 4.2 Reindexación de Archivo Específico#

```bash
# (Futuro) Reindexar un archivo específico
curl -X POST http://localhost:8000/api/v1/kag/ingest \
  -H "Content-Type: application/json" \
  -d '{"files": ["app/gateway/main.py"], "force_reindex": true}'
```

### 4.3 Frecuencia Recomendada#

| Entorno | Frecuencia | Trigger |
|---------|------------|---------|
| Desarrollo | Manual (cuando cambia código) | Developer |
| Staging | Diario (cron job) | `0 2 * * *` |
| Producción | Semanal | `0 2 * * 0` |

---

## 5. Backup de MinIO

### 5.1 Backup de Bucket de Documentación#

```bash
# Instalar mc (MinIO Client) si no lo tienes
# https://min.io/docs/minio-client.html

# Configurar alias
mc alias set local http://localhost:9000 minioadmin changeme-strong-password

# Listar buckets
mc ls local/

# Backup del bucket de documentación
mc cp -r local/atlas-documentacion /backups/minio-$(date +%Y%m%d)/

# Backup del bucket de fuentes KAG
mc cp -r local/kag-sources /backups/kag-sources-$(date +%Y%m%d)/
```

### 5.2 Restaurar Backup#

```bash
# Restaurar bucket
mc cp -r /backups/minio-20260428/ local/atlas-documentacion
```

### 5.3 Política de Retención#

```bash
# Borrar backups de hace más de 30 días
find /backups/ -type d -mtime +30 -exec rm -rf {} \;
```

---

## 6. Consideraciones de Redis/RabbitMQ

### 6.1 Redis (Jobs KAG)#

```bash
# Verificar conexión
docker exec redis redis-cli PING

# Ver jobs KAG activos
docker exec redis redis-cli --scan --pattern "kag:job:*"

# Obtener detalles de un job
docker exec redis redis-cli GET "kag:job:{job_id}"
```

### 6.2 RabbitMQ (Indexación Asíncrona)#

```bash
# Acceder a management UI
open http://localhost:15672  # Usuario: rabbitmq_user / Password: changeme-strong-password

# Ver colas KAG
docker exec rabbitmq rabbitmqctl list_queues name messages

# Debe mostrar: kag.index.queue, kag.index.retry.queue, etc.
```

---

## 7. Seguridad en Producción

### 7.1 Checklist Pre-Despliegue#

```bash
# 1. Cambiar TODAS las contraseñas
grep -n "changeme\|guest\|openspg" .env

# 2. Comentar puertos expuestos en docker-compose.kag.yml
# Editar: comentar "8887:8887", "17474:7474", etc.

# 3. Verificar que KAG no sea accesible desde internet
curl -s http://tu-servidor-publico:8887/health
# Debe dar timeout o connection refused
```

### 7.2 Firewall#

```bash
# Solo exponer puerto 8000 (gateway)
ufw allow 8000/tcp
ufw deny 8887/tcp    # KAG
ufw deny 6379/tcp    # Redis
ufw deny 5672/tcp    # RabbitMQ
ufw deny 9000/tcp    # MinIO API
ufw enable
```

### 7.3 HTTPS/TLS#

```bash
# Usar proxy inverso (NGINX) con Let's Encrypt
# /etc/nginx/sites-available/documentador:
server {
    listen 443 ssl;
    server_name docs.tudominio.com;

    ssl_certificate /etc/letsencrypt/live/docs.tudominio.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/docs.tudominio.com/privkey.pem;

    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

---

## 8. Checklist de Despliegue

### ✅ Antes de Desplegar#

- [ ] **Variables de entorno**: Editar `.env` con credenciales fuertes
- [ ] **KAG_PASSWORD**: Cambiar de "openspg@kag" a algo único
- [ ] **INTERNAL_API_KEY**: Generar nueva con `python -c "import secrets; print(secrets.token_urlsafe(32))"`
- [ ] **Puertos**: Comentar mapeos en `docker-compose.kag.yml` (excepto para debug)
- [ ] **Firewall**: Configurar ufw/iptables solo para puerto 8000
- [ ] **HTTPS**: Configurar proxy inverso con TLS
- [ ] **Backup**: Configurar backup automático de MinIO
- [ ] **Monitoreo**: Verificar que Prometheus metrics esté accesible

### ✅ Después de Desplegar#

- [ ] **Health Check**: Verificar `/api/v1/kag/health`
- [ ] **Indexación**: Ejecutar primera indexación manual
- [ ] **Consulta**: Probar con `/api/v1/kag/query`
- [ ] **Logs**: Verificar que no hay secretos expuestos
- [ ] **Métricas**: Acceder a `/metrics` y verificar `kag_*`

---

## 9. Troubleshooting

### 9.1 KAG no inicia#

**Síntoma**: `docker compose -f docker-compose.kag.yml ps` muestra "unhealthy"

**Diagnóstico**:
```bash
# Ver logs
docker compose -f docker-compose.kag.yml logs kag-server

# Verificar memoria (KAG requiere mucha)
docker stats kag-server
```

**Solución**:
- Aumentar memoria en `docker-compose.kag.yml`: `Xmx8192m` → `Xmx16384m`
- Verificar que Neo4j esté corriendo: `docker compose -f docker-compose.kag.yml logs kag-neo4j`

### 9.2 Indexación falla silenciosamente#

**Síntoma**: Jobs en estado "pending" por mucho tiempo

**Diagnóstico**:
```bash
# Ver cola RabbitMQ
docker exec rabbitmq rabbitmqctl list_queues name messages

# Ver logs de worker (cuando se implemente)
docker logs kag-indexing-worker
```

**Solución**:
- Verificar que RabbitMQ esté configurado correctamente en `app/knowledge/config.py`
- Revisar logs de Redis: `docker logs redis`

### 9.3 Consultas devuelven vacío#

**Síntoma**: `"sources": []` en respuestas

**Diagnóstico**:
```bash
# Verificar que la indexación se haya completado
curl http://localhost:8000/api/v1/kag/jobs/{job_id}

# Ver manualmente en Neo4j
docker exec -it kag-neo4j cypher-shell -u neo4j -p neo4j@openspg
# En Neo4j: MATCH (n) RETURN n LIMIT 10;
```

**Solución**:
- Forzar reindexación: `curl -X POST /api/v1/kag/reindex`
- Verificar `DOC_SOURCE_ROOT` y extensiones permitidas

---

## 10. Resumen de Comandos Útiles

| Comando | Descripción |
|----------|-------------|
| `docker compose -f docker-compose.kag.yml up -d` | Levantar KAG |
| `curl http://localhost:8887/health` | Health check KAG |
| `curl http://localhost:8000/api/v1/kag/health` | Health via gateway |
| `curl -X POST /api/v1/kag/ingest` | Indexar documentos |
| `curl -X POST /api/v1/kag/query` | Consultar KAG |
| `curl -X POST /api/v1/kag/generate-doc` | Generar documentación |
| `pytest tests/knowledge/ -v` | Tests KAG |
| `docker compose -f docker-compose.kag.yml logs -f` | Ver logs KAG |
| `mc ls local/kag-sources` | Listar fuentes en MinIO |

---

> "Las operaciones no son un lujo, son la diferencia entre un sistema que sobrevive y uno que colapsa." — Arquitecto Senior
