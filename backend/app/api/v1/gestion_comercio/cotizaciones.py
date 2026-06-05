"""
Módulo 6 — Cotización de Daños
El taller envía una cotización al cliente con desglose de ítems y precio total.
El cliente puede aceptar o rechazar antes de que se inicie el servicio.
"""
import logging
from typing import List, Optional
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_role
from app.models.cotizacion import Cotizacion
from app.models.emergencia import Emergencia
from app.models.taller import Taller
from app.core.socket_manager import manager
from app.schemas.ws_events import WSEvent

router = APIRouter(prefix="/cotizaciones", tags=["Cotizaciones"])
logger = logging.getLogger(__name__)


# ─── Schemas ──────────────────────────────────────────────────────

class ItemCotizacion(BaseModel):
    descripcion: str
    cantidad: int = 1
    precio_unitario: float


class CotizacionCreate(BaseModel):
    emergencia_id: int
    items: List[ItemCotizacion]
    notas: Optional[str] = None
    tiempo_estimado_min: Optional[int] = None


class CotizacionOut(BaseModel):
    id: int
    emergencia_id: int
    items: list
    monto_total: float
    tiempo_estimado_min: Optional[int]
    notas: Optional[str]
    estado: str

    class Config:
        from_attributes = True


class RespuestaCotizacion(BaseModel):
    acepta: bool
    motivo_rechazo: Optional[str] = None


# ─── Endpoints ────────────────────────────────────────────────────

@router.post("", response_model=CotizacionOut, status_code=status.HTTP_201_CREATED)
async def crear_cotizacion(
    data: CotizacionCreate,
    db: AsyncSession = Depends(get_db),
    current=Depends(require_role("tecnico", "admin", "admin_tenant")),
):
    """
    El taller crea/actualiza la cotización para una emergencia.
    Emite evento WebSocket al cliente para que la vea en tiempo real.
    """
    # Verificar que la emergencia existe y pertenece al taller del usuario
    em_res = await db.execute(
        select(Emergencia).where(Emergencia.id == data.emergencia_id)
    )
    emergencia = em_res.scalar_one_or_none()
    if not emergencia:
        raise HTTPException(status_code=404, detail="Emergencia no encontrada.")

    taller_cod = current.get("taller")
    if taller_cod and emergencia.idTaller != taller_cod:
        raise HTTPException(status_code=403, detail="No tienes acceso a esta emergencia.")

    # Calcular total
    total = sum(
        item.precio_unitario * item.cantidad for item in data.items
    )
    items_dict = [i.model_dump() for i in data.items]

    # ¿Ya existe una cotización?
    existing_res = await db.execute(
        select(Cotizacion).where(Cotizacion.emergencia_id == data.emergencia_id)
    )
    cot = existing_res.scalar_one_or_none()

    if cot:
        cot.items = items_dict
        cot.monto_total = Decimal(str(total))
        cot.notas = data.notas
        cot.tiempo_estimado_min = data.tiempo_estimado_min
        cot.estado = "pendiente"
    else:
        cot = Cotizacion(
            emergencia_id=data.emergencia_id,
            items=items_dict,
            monto_total=Decimal(str(total)),
            notas=data.notas,
            tiempo_estimado_min=data.tiempo_estimado_min,
            estado="pendiente",
            tenant_id=emergencia.tenant_id,
        )
        db.add(cot)

    # Actualizar tiempo estimado en la emergencia
    if data.tiempo_estimado_min:
        emergencia.tiempo_estimado_min = data.tiempo_estimado_min

    await db.commit()
    await db.refresh(cot)

    # Notificar al cliente via WebSocket
    if emergencia.tenant_id:
        try:
            await manager.publish_to_incident(
                emergencia.tenant_id,
                emergencia.id,
                WSEvent.COTIZACION_ENVIADA,
                {
                    "cotizacion_id": cot.id,
                    "monto_total": float(cot.monto_total),
                    "tiempo_estimado_min": cot.tiempo_estimado_min,
                    "items": cot.items,
                },
            )
        except Exception as e:
            logger.warning("WS emit error al enviar cotización: %s", e)

    return CotizacionOut(
        id=cot.id,
        emergencia_id=cot.emergencia_id,
        items=cot.items,
        monto_total=float(cot.monto_total),
        tiempo_estimado_min=cot.tiempo_estimado_min,
        notas=cot.notas,
        estado=cot.estado,
    )


@router.get("/emergencia/{emergencia_id}", response_model=Optional[CotizacionOut])
async def obtener_cotizacion(
    emergencia_id: int,
    db: AsyncSession = Depends(get_db),
    current=Depends(get_current_user),
):
    """Obtiene la cotización de una emergencia."""
    cot_res = await db.execute(
        select(Cotizacion).where(Cotizacion.emergencia_id == emergencia_id)
    )
    cot = cot_res.scalar_one_or_none()
    if not cot:
        return None
    return CotizacionOut(
        id=cot.id,
        emergencia_id=cot.emergencia_id,
        items=cot.items,
        monto_total=float(cot.monto_total),
        tiempo_estimado_min=cot.tiempo_estimado_min,
        notas=cot.notas,
        estado=cot.estado,
    )


@router.post("/{cotizacion_id}/responder", response_model=CotizacionOut)
async def responder_cotizacion(
    cotizacion_id: int,
    respuesta: RespuestaCotizacion,
    db: AsyncSession = Depends(get_db),
    current=Depends(require_role("cliente")),
):
    """
    El cliente acepta o rechaza la cotización.
    Emite evento WebSocket al taller con la decisión.
    """
    cot_res = await db.execute(select(Cotizacion).where(Cotizacion.id == cotizacion_id))
    cot = cot_res.scalar_one_or_none()
    if not cot:
        raise HTTPException(status_code=404, detail="Cotización no encontrada.")

    if cot.estado != "pendiente":
        raise HTTPException(status_code=400, detail=f"La cotización ya fue {cot.estado}.")

    # Verificar que la emergencia pertenece al cliente
    em_res = await db.execute(
        select(Emergencia).where(
            Emergencia.id == cot.emergencia_id,
            Emergencia.idCliente == current["user_id"],
        )
    )
    if not em_res.scalar_one_or_none():
        raise HTTPException(status_code=403, detail="No tienes acceso a esta cotización.")

    cot.estado = "aceptada" if respuesta.acepta else "rechazada"
    await db.commit()
    await db.refresh(cot)

    # Notificar al taller via WebSocket
    emergencia_id = cot.emergencia_id
    tenant_id = cot.tenant_id
    if tenant_id:
        try:
            evento = WSEvent.COTIZACION_ACEPTADA if respuesta.acepta else WSEvent.COTIZACION_RECHAZADA
            await manager.publish_to_incident(
                tenant_id, emergencia_id, evento,
                {
                    "cotizacion_id": cot.id,
                    "acepta": respuesta.acepta,
                    "motivo_rechazo": respuesta.motivo_rechazo,
                },
            )
        except Exception as e:
            logger.warning("WS emit error en responder cotización: %s", e)

    return CotizacionOut(
        id=cot.id,
        emergencia_id=cot.emergencia_id,
        items=cot.items,
        monto_total=float(cot.monto_total),
        tiempo_estimado_min=cot.tiempo_estimado_min,
        notas=cot.notas,
        estado=cot.estado,
    )
