# PIAEV — Plataforma Inteligente de Atención de Emergencias Vehiculares

Stack: FastAPI · PostgreSQL · Redis · Angular 17 PWA · Flutter · Docker

---

## Levantar el proyecto desde cero

### Requisitos
- Docker + Docker Compose instalados
- Git

### 1. Clonar el repositorio

```bash
git clone <repo-url>
cd Taller_Parcial1-main
```

### 2. Configurar variables de entorno

```bash
cp backend/.env.example backend/.env
```

Editar `backend/.env` con tus valores:

```env
# Base de datos (Docker usa "db" como host)
DB_USER=postgres
DB_PASSWORD=password
DB_HOST=localhost        # <- en Docker se sobreescribe a "db"
DB_PORT=5432
DB_NAME=emergencias_vehiculares

# Redis (Docker sobreescribe a "redis")
REDIS_URL=redis://localhost:6379/0

# JWT — cambiar en producción
SECRET_KEY=piaev_super_secret_key_cambiar_en_produccion

# IA (opcional — sin esto el análisis de IA queda deshabilitado)
OPENROUTER_API_KEY=

# Pagos — por defecto usa el mock gateway sin necesidad de Stripe
USE_MOCK_PAYMENT=True
STRIPE_SECRET_KEY=       # solo si USE_MOCK_PAYMENT=False
```

### 3. Levantar con Docker Compose

```bash
docker-compose up --build
```

Docker levantará automáticamente:
| Servicio   | Puerto | Descripción |
|------------|--------|-------------|
| backend    | 8000   | FastAPI + migraciones automáticas |
| db         | 5432   | PostgreSQL 16 |
| redis      | 6379   | Redis 7 (Pub/Sub WebSockets) |
| frontend   | 4200   | Angular compilado + Nginx |

Las migraciones de Alembic se aplican automáticamente al iniciar el backend.

### 4. Verificar que todo funciona

```bash
# Health check
curl http://localhost:8000/health

# Documentación interactiva
open http://localhost:8000/docs

# Frontend Angular
open http://localhost:4200
```

---

## Desarrollo local (sin Docker)

### Backend

```bash
cd backend

# Crear entorno virtual
python -m venv .venv
source .venv/bin/activate        # Linux/Mac
.venv\Scripts\activate           # Windows

# Instalar dependencias
pip install -r requirements.txt

# Levantar PostgreSQL y Redis localmente, luego:
alembic upgrade head

# Iniciar servidor
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend Angular

```bash
cd frontend
npm install --legacy-peer-deps
npm start
# Disponible en http://localhost:4200
```

### Flutter

```bash
cd tallermovil
flutter pub get
flutter run
```

---

## Arquitectura multi-tenant

- Cada registro de `Taller`, `Cliente`, `Emergencia`, `Pago` y `MensajeChat` tiene `tenant_id`
- El JWT incluye `tenant_id` en su payload
- Todos los endpoints filtran por `tenant_id` del usuario autenticado
- `admin_plataforma` puede ver todos los tenants

**Roles disponibles:**
| Rol | Acceso |
|-----|--------|
| `cliente` | Solo sus propias emergencias |
| `tecnico` | Emergencias asignadas a su taller |
| `admin_tenant` | Todo el tenant (su red de talleres) |
| `admin_plataforma` | Todos los tenants |

---

## WebSockets en tiempo real

Canales disponibles (requieren token JWT como query param `?token=...`):

```
ws://localhost:8000/ws/incidente/{tenant_id}/{incidente_id}?token=JWT
ws://localhost:8000/ws/tenant/{tenant_id}?token=JWT
ws://localhost:8000/ws/user/{tenant_id}/{user_id}?token=JWT
```

Eventos emitidos:
- `estado_cambio` — cambio de estado del incidente
- `taller_asignado` — taller acepta la emergencia
- `en_camino` — taller en camino
- `gps_update` — coordenadas GPS en tiempo real
- `nuevo_mensaje` — mensaje de chat
- `cotizacion_enviada` — taller envía cotización
- `cotizacion_aceptada/rechazada` — cliente responde
- `pago_confirmado` — pago procesado

---

## Flujo de pago (Mock Gateway)

```
POST /api/v1/pagos/mock/crear-orden   → { order_id, pago_id, monto }
POST /api/v1/pagos/mock/pagar         → { transaction_id }
POST /api/v1/pagos/mock/confirmar     → { status: "confirmed", monto_total }
```

Sin credenciales de Stripe. Para usar Stripe real: `USE_MOCK_PAYMENT=False` en `.env`.

---

## Modo offline

**Flutter:** las emergencias se guardan en SQLite local al no haber red y se sincronizan automáticamente al recuperar conexión.

**Angular PWA:** las operaciones se encolan en IndexedDB y se envían al servidor al volver online.

**Endpoint idempotente:**
```
POST /api/v1/sync/emergencias   body: { local_uuid, ...campos }
POST /api/v1/sync/emergencias/bulk   body: { emergencias: [...] }
```
El campo `local_uuid` garantiza que la misma emergencia no se cree dos veces.

---

## KPIs disponibles

```
GET /api/v1/analytics/resumen
GET /api/v1/analytics/tiempo-asignacion
GET /api/v1/analytics/tiempo-llegada
GET /api/v1/analytics/incidentes-por-tipo
GET /api/v1/analytics/talleres-eficientes
GET /api/v1/analytics/zonas-calor
GET /api/v1/analytics/cancelados
GET /api/v1/analytics/sla?sla_minutos=30
```

Dashboard disponible en: `http://localhost:4200/app/analytics`

---

## Despliegue en VPS / AWS / GCP

### Variables de entorno para producción

```env
APP_ENV=production
DEBUG=False
LOG_FORMAT=json
SECRET_KEY=<clave-aleatoria-min-32-chars>
CORS_ORIGINS=https://tudominio.com
DB_HOST=<ip-o-hostname-postgres>
REDIS_URL=redis://<ip-redis>:6379/0
```

### Escalar el backend horizontalmente

El backend no guarda estado en memoria (usa Redis para WebSockets). Para escalar:

```yaml
# docker-compose.override.yml
services:
  backend:
    deploy:
      replicas: 3
```

Los WebSockets funcionan en múltiples instancias gracias al Redis Pub/Sub.

### Health check para load balancer

```
GET http://backend:8000/health
```
Responde `200 OK` cuando PostgreSQL y Redis están disponibles, `503` si hay degradación.

---

## Estructura del proyecto

```
Taller_Parcial1-main/
├── docker-compose.yml
├── backend/
│   ├── Dockerfile
│   ├── .env
│   ├── main.py
│   ├── requirements.txt
│   ├── alembic/
│   │   └── versions/
│   │       └── e1a2b3c4d5e6_add_multi_tenant_support.py
│   └── app/
│       ├── api/v1/
│       │   ├── analytics/kpis.py       ← KPIs SQL
│       │   ├── sync/sync.py            ← Endpoint offline idempotente
│       │   ├── tenants/tenants.py      ← Gestión de tenants
│       │   ├── gestion_comercio/
│       │   │   ├── cotizaciones.py     ← Cotización + WS
│       │   │   ├── seleccion_taller.py ← Selección por cliente
│       │   │   └── mock_pagos.py       ← Mock payment flow
│       │   └── ws.py                   ← WebSocket endpoints
│       ├── core/
│       │   ├── config.py               ← Settings (Redis, CORS, mock)
│       │   ├── logging_config.py       ← JSON structured logging
│       │   ├── socket_manager.py       ← Redis Pub/Sub manager
│       │   └── context.py              ← tenant_id per-request context
│       ├── models/
│       │   ├── tenant.py               ← Tenant model
│       │   ├── cotizacion.py           ← Cotizacion model
│       │   └── ...                     ← todos con tenant_id
│       ├── schemas/
│       │   └── ws_events.py            ← Tipos de eventos WS
│       └── services/
│           ├── mock_payment_service.py ← Mock Gateway
│           └── chat_service.py         ← Chat via Redis WS
├── frontend/
│   ├── Dockerfile
│   ├── nginx.conf
│   └── src/app/
│       ├── features/analytics/         ← Dashboard KPIs
│       └── core/services/
│           ├── socket.service.ts       ← WS con backoff exponencial
│           ├── analytics.service.ts    ← KPI HTTP client
│           └── offline-queue.service.ts ← IndexedDB queue
└── tallermovil/
    └── lib/core/sync/
        ├── offline_db.dart             ← SQLite local
        ├── connectivity_service.dart   ← Monitor de red
        └── sync_service.dart           ← Auto-sync al recuperar red
```
