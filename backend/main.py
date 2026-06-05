"""
Plataforma Inteligente de Atención de Emergencias Vehiculares
Backend FastAPI — Punto de entrada principal

Arquitectura de paquetes (Ciclo 3):
  ┌─────────────────────────────────────────────────────────────────┐
  │  PAQUETE                  │  CASOS DE USO                       │
  ├───────────────────────────┼─────────────────────────────────────┤
  │  perfil_seguridad         │  CU01 CU02 CU03 CU06 CU07 CU13     │
  │  gestion_ia               │  CU04 CU08 CU09 CU10 CU11 CU12     │
  │  gestion_comercio         │  CU05 CU14 CU15                     │
  └───────────────────────────┴─────────────────────────────────────┘
"""
import logging
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.logging_config import setup_logging
from app.core.database import engine, Base
from app.core.audit import register_audit_listeners
from app.core.context import set_ip_context, set_user_context

# Configurar logging antes de cualquier otra importación
setup_logging()
logger = logging.getLogger(__name__)

# ─── Importar todos los modelos para que Alembic los detecte ──────
from app.models import *  # noqa: F401, F403

# ─── Paquetes de la nueva arquitectura ────────────────────────────
from app.api.v1.perfil_seguridad import router as perfil_seguridad_router
from app.api.v1.gestion_ia import router as gestion_ia_router
from app.api.v1.gestion_comercio import router as gestion_comercio_router
from app.api.v1.gestion_comercio.cu16_chat import router as chat_router
from app.api.v1.catalogos import router as catalogos_router
from app.api.v1 import ws

# ─── Inicializar Auditoría Universal ────────────────────────────
register_audit_listeners(Base)

app = FastAPI(
    title=settings.APP_NAME,
    version="3.0.0",
    description="""
## Plataforma de Emergencias Vehiculares — Ciclo 3

### Arquitectura de Paquetes

| Paquete | Responsabilidad | CUs |
|---|---|---|
| **Gestión Perfil y Seguridad** | Autenticación, roles y disponibilidad operativa | CU01–CU03, CU06–CU07, CU13 |
| **Gestión IA** | Clasificación, priorización, ficha técnica y motor de asignación | CU04, CU08–CU12 |
| **Gestión Comercio** | Solicitudes, historial e transacciones financieras | CU05, CU14–CU15 |
    """,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ─── Configuración Almacenamiento Multimedia (Storage) ────────────
UPLOADS_DIR = "uploads"
os.makedirs(UPLOADS_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOADS_DIR), name="uploads")

# ─── CORS — orígenes cargados desde .env ──────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS_LIST,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Middleware de Contexto (IP y Usuario) ───────────────────────
@app.middleware("http")
async def context_middleware(request: Request, call_next):
    ip = request.client.host if request.client else "unknown"
    set_ip_context(ip)
    set_user_context(None)
    response = await call_next(request)
    return response

# ─── Registrar paquetes ───────────────────────────────────────────
PREFIX = settings.API_V1_PREFIX

app.include_router(perfil_seguridad_router, prefix=PREFIX)
app.include_router(gestion_comercio_router, prefix=PREFIX)
app.include_router(chat_router, prefix=PREFIX)
app.include_router(gestion_ia_router, prefix=PREFIX)
app.include_router(ws.router, prefix="/api/v1")
app.include_router(catalogos_router, prefix=PREFIX)

# ─── Importar routers de nuevos módulos ───────────────────────────
try:
    from app.api.v1.tenants import router as tenants_router
    app.include_router(tenants_router, prefix=PREFIX)
except ImportError:
    pass

try:
    from app.api.v1.analytics import router as analytics_router
    app.include_router(analytics_router, prefix=PREFIX)
except ImportError:
    pass

try:
    from app.api.v1.sync import router as sync_router
    app.include_router(sync_router, prefix=PREFIX)
except ImportError:
    pass

try:
    from app.api.v1.gestion_comercio.cotizaciones import router as cotizaciones_router
    app.include_router(cotizaciones_router, prefix=PREFIX)
except ImportError:
    pass

try:
    from app.api.v1.gestion_comercio.seleccion_taller import router as seleccion_router
    app.include_router(seleccion_router, prefix=PREFIX)
except ImportError:
    pass

try:
    from app.api.v1.gestion_comercio.mock_pagos import router as mock_pagos_router
    app.include_router(mock_pagos_router, prefix=PREFIX)
except ImportError:
    pass


# ─── Health Check ─────────────────────────────────────────────────
@app.get("/health", tags=["Health"])
async def health_check():
    """
    Endpoint de salud para Docker healthcheck, load balancers y monitoreo.
    Verifica conectividad con PostgreSQL y Redis.
    """
    import asyncpg
    import redis.asyncio as aioredis

    checks: dict = {}

    # Verificar PostgreSQL
    try:
        conn = await asyncpg.connect(
            user=settings.DB_USER,
            password=settings.DB_PASSWORD,
            host=settings.DB_HOST,
            port=int(settings.DB_PORT),
            database=settings.DB_NAME,
            timeout=3,
        )
        await conn.fetchval("SELECT 1")
        await conn.close()
        checks["database"] = "ok"
    except Exception as e:
        checks["database"] = f"error: {e}"
        logger.error("Health check DB failed: %s", e)

    # Verificar Redis
    try:
        r = aioredis.from_url(settings.REDIS_URL, socket_connect_timeout=3)
        await r.ping()
        await r.aclose()
        checks["redis"] = "ok"
    except Exception as e:
        checks["redis"] = f"error: {e}"
        logger.warning("Health check Redis failed (non-fatal): %s", e)

    overall = "ok" if all(v == "ok" for v in checks.values()) else "degraded"
    status_code = 200 if overall == "ok" else 503

    return JSONResponse(
        status_code=status_code,
        content={
            "status": overall,
            "version": "3.0.0",
            "env": settings.APP_ENV,
            "checks": checks,
            "paquetes": ["perfil_seguridad", "gestion_ia", "gestion_comercio", "analytics"],
        },
    )


@app.get("/", tags=["Health"])
async def root():
    return {
        "status": "ok",
        "version": "3.0.0",
        "message": "Plataforma de Emergencias Vehiculares operativa.",
        "docs": "/docs",
    }


@app.on_event("startup")
async def on_startup():
    logger.info(
        "PIAEV backend iniciado",
        extra={
            "env": settings.APP_ENV,
            "debug": settings.DEBUG,
            "redis": settings.REDIS_URL,
        },
    )
