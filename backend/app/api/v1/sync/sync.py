"""
Módulo 5 — Sincronización Offline
Endpoint idempotente que acepta emergencias creadas offline con un UUID local.
Evita duplicados usando el campo local_uuid en la tabla emergencia.
"""
import datetime
import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.emergencia import Emergencia
from app.models.estado import Estado
from app.models.historial_estado import HistorialEstado
from app.models.pago import Pago
from app.models.vehiculo import Vehiculo

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/sync", tags=["Sync — Offline"])


class EmergenciaSyncCreate(BaseModel):
    """Payload para sincronización de emergencia creada offline."""
    local_uuid: str                          # UUID generado en el dispositivo
    descripcion: str
    texto_adicional: Optional[str] = None
    direccion: str
    latitud: Optional[float] = None
    longitud: Optional[float] = None
    hora: str                                # "HH:MM:SS"
    placaVehiculo: str
    audio_url: Optional[str] = None
    evidencias_urls: List[str] = []
    created_at_local: Optional[str] = None  # ISO timestamp del dispositivo


class SyncResponse(BaseModel):
    local_uuid: str
    server_id: Optional[int] = None
    status: str                              # "created" | "already_exists" | "error"
    message: str


class BulkSyncRequest(BaseModel):
    emergencias: List[EmergenciaSyncCreate]


@router.post("/emergencias", response_model=SyncResponse, status_code=status.HTTP_200_OK)
async def sync_emergencia(
    data: EmergenciaSyncCreate,
    db: AsyncSession = Depends(get_db),
    current=Depends(get_current_user),
):
    """
    Sincroniza una emergencia creada offline.
    Idempotente: si el local_uuid ya existe, retorna el ID existente sin crear duplicado.
    """
    if current.get("role") != "cliente":
        raise HTTPException(status_code=403, detail="Solo clientes pueden sincronizar emergencias.")

    cliente_id = current["user_id"]
    tenant_id = current.get("tenant_id")

    # ── 1. Verificar idempotencia ──────────────────────────────────
    existing = await db.execute(
        select(Emergencia).where(Emergencia.local_uuid == data.local_uuid)
    )
    existing_em = existing.scalar_one_or_none()
    if existing_em:
        logger.info("Sync: local_uuid=%s ya existe como id=%d", data.local_uuid, existing_em.id)
        return SyncResponse(
            local_uuid=data.local_uuid,
            server_id=existing_em.id,
            status="already_exists",
            message="Emergencia ya sincronizada previamente.",
        )

    # ── 2. Validar vehículo ────────────────────────────────────────
    veh_res = await db.execute(
        select(Vehiculo).where(
            Vehiculo.placa == data.placaVehiculo,
            Vehiculo.idCliente == cliente_id,
        )
    )
    if not veh_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Vehículo no encontrado o no pertenece al cliente.")

    # ── 3. Estado inicial ─────────────────────────────────────────
    estado_res = await db.execute(select(Estado).where(Estado.nombre == "PENDIENTE"))
    estado = estado_res.scalar_one_or_none()
    if not estado:
        raise HTTPException(status_code=500, detail="Estado PENDIENTE no encontrado. Ejecute el seed.")

    # Parsear hora
    try:
        hora_obj = datetime.time.fromisoformat(data.hora)
    except Exception:
        hora_obj = datetime.datetime.now().time()

    # ── 4. Crear emergencia ────────────────────────────────────────
    emergencia = Emergencia(
        local_uuid=data.local_uuid,
        descripcion=data.descripcion,
        texto_adicional=data.texto_adicional,
        direccion=data.direccion,
        latitud=data.latitud,
        longitud=data.longitud,
        fecha=datetime.date.today(),
        hora=hora_obj,
        idTaller=None,
        idPrioridad=1,       # BAJA por defecto (sin IA en sync offline)
        idCategoria=5,       # OTROS por defecto
        idCliente=cliente_id,
        placaVehiculo=data.placaVehiculo,
        audio_url=data.audio_url,
        es_valida=True,
        idEstado=estado.id,
        tenant_id=tenant_id,
    )
    db.add(emergencia)
    await db.flush()

    # ── 5. Historial de estado ────────────────────────────────────
    historial = HistorialEstado(idEmergencia=emergencia.id, idEstado=estado.id)
    db.add(historial)

    # ── 6. Pago inicial ───────────────────────────────────────────
    pago = Pago(
        monto=0, monto_comision=0,
        cliente_id=cliente_id,
        emergencia_id=emergencia.id,
        estado="PENDIENTE",
        tenant_id=tenant_id,
    )
    db.add(pago)

    # ── 7. Evidencias ─────────────────────────────────────────────
    from app.models.evidencia import Evidencia
    for url in data.evidencias_urls:
        db.add(Evidencia(direccion=url, idEmergencia=emergencia.id))

    await db.commit()
    logger.info("Sync: emergencia creada id=%d local_uuid=%s", emergencia.id, data.local_uuid)

    return SyncResponse(
        local_uuid=data.local_uuid,
        server_id=emergencia.id,
        status="created",
        message="Emergencia sincronizada correctamente.",
    )


@router.post("/emergencias/bulk", response_model=List[SyncResponse])
async def bulk_sync_emergencias(
    payload: BulkSyncRequest,
    db: AsyncSession = Depends(get_db),
    current=Depends(get_current_user),
):
    """
    Sincroniza múltiples emergencias offline en una sola petición.
    Útil al recuperar conexión después de un período largo sin internet.
    """
    results = []
    for item in payload.emergencias:
        try:
            result = await sync_emergencia(item, db, current)
            results.append(result)
        except HTTPException as e:
            results.append(SyncResponse(
                local_uuid=item.local_uuid,
                server_id=None,
                status="error",
                message=e.detail,
            ))
    return results
