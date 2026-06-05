"""
Módulo 6 — Selección de Taller por el Cliente
El cliente puede elegir entre talleres disponibles según distancia, calificación y precio.
"""
import math
import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_role
from app.models.taller import Taller
from app.models.emergencia import Emergencia
from app.models.asignacion_especialidad import AsignacionEspecialidad
from app.models.categoria_problema import CategoriaProblema
from app.services.emergencia_service import haversine_distance

router = APIRouter(prefix="/seleccion-taller", tags=["Selección de Taller"])
logger = logging.getLogger(__name__)


class TallerDisponibleOut(BaseModel):
    cod: str
    nombre: str
    direccion: str
    latitud: Optional[float]
    longitud: Optional[float]
    distancia_km: float
    tiempo_estimado_min: int
    estado: str


class SeleccionarTallerRequest(BaseModel):
    emergencia_id: int
    taller_cod: str


@router.get("/{emergencia_id}", response_model=List[TallerDisponibleOut])
async def listar_talleres_disponibles(
    emergencia_id: int,
    radio_km: float = Query(default=20.0, description="Radio de búsqueda en km"),
    db: AsyncSession = Depends(get_db),
    current=Depends(require_role("cliente")),
):
    """
    Lista talleres disponibles para una emergencia, ordenados por distancia.
    El cliente puede elegir cuál prefiere basándose en distancia y tiempo estimado.
    """
    em_res = await db.execute(
        select(Emergencia).where(
            Emergencia.id == emergencia_id,
            Emergencia.idCliente == current["user_id"],
        )
    )
    emergencia = em_res.scalar_one_or_none()
    if not emergencia:
        raise HTTPException(status_code=404, detail="Emergencia no encontrada.")

    if emergencia.idTaller:
        raise HTTPException(status_code=400, detail="Esta emergencia ya tiene un taller asignado.")

    # Obtener especialidad requerida por la categoría
    cat_res = await db.execute(
        select(CategoriaProblema).where(CategoriaProblema.id == emergencia.idCategoria)
    )
    categoria = cat_res.scalar_one_or_none()
    especialidad_requerida = categoria.idEspecialidad if categoria else None

    # Filtrar talleres del mismo tenant con la especialidad requerida
    query = select(Taller).where(Taller.estado == "ACTIVO")
    if emergencia.tenant_id:
        query = query.where(Taller.tenant_id == emergencia.tenant_id)

    talleres_res = await db.execute(query)
    todos_talleres = talleres_res.scalars().all()

    # Si hay especialidad requerida, filtrar por ella
    if especialidad_requerida:
        esp_res = await db.execute(
            select(AsignacionEspecialidad.idTaller).where(
                AsignacionEspecialidad.idEspecialidad == especialidad_requerida
            )
        )
        talleres_con_esp = {r[0] for r in esp_res.all()}
        todos_talleres = [t for t in todos_talleres if t.cod in talleres_con_esp]

    # Calcular distancia y filtrar por radio
    resultado: List[TallerDisponibleOut] = []
    for taller in todos_talleres:
        if not taller.latitud or not taller.longitud:
            continue
        if not emergencia.latitud or not emergencia.longitud:
            distancia = 0.0
        else:
            distancia = haversine_distance(
                emergencia.latitud, emergencia.longitud,
                taller.latitud, taller.longitud,
            )

        if distancia > radio_km:
            continue

        # Tiempo estimado: 2.5 min/km + 5 min base
        tiempo_estimado = max(5, round(distancia * 2.5 + 5))

        resultado.append(TallerDisponibleOut(
            cod=taller.cod,
            nombre=taller.nombre,
            direccion=taller.direccion,
            latitud=taller.latitud,
            longitud=taller.longitud,
            distancia_km=round(distancia, 2),
            tiempo_estimado_min=tiempo_estimado,
            estado=taller.estado,
        ))

    # Ordenar por distancia
    resultado.sort(key=lambda t: t.distancia_km)
    return resultado


@router.post("/elegir", status_code=200)
async def cliente_elige_taller(
    data: SeleccionarTallerRequest,
    db: AsyncSession = Depends(get_db),
    current=Depends(require_role("cliente")),
):
    """
    El cliente selecciona un taller específico para su emergencia.
    Esto asigna provisionalmente el taller sin necesitar confirmación.
    """
    em_res = await db.execute(
        select(Emergencia).where(
            Emergencia.id == data.emergencia_id,
            Emergencia.idCliente == current["user_id"],
        )
    )
    emergencia = em_res.scalar_one_or_none()
    if not emergencia:
        raise HTTPException(status_code=404, detail="Emergencia no encontrada.")

    if emergencia.idTaller:
        raise HTTPException(status_code=400, detail="Ya tiene taller asignado.")

    taller_res = await db.execute(select(Taller).where(Taller.cod == data.taller_cod))
    taller = taller_res.scalar_one_or_none()
    if not taller:
        raise HTTPException(status_code=404, detail="Taller no encontrado.")

    emergencia.idTaller = data.taller_cod
    await db.commit()

    # Notificar al taller via WebSocket
    from app.core.socket_manager import manager
    from app.schemas.ws_events import WSEvent
    if emergencia.tenant_id:
        try:
            await manager.publish_to_tenant(
                emergencia.tenant_id,
                WSEvent.TALLER_ASIGNADO,
                {
                    "emergencia_id": emergencia.id,
                    "taller_cod": data.taller_cod,
                    "mensaje": "El cliente te ha seleccionado directamente.",
                },
            )
        except Exception as e:
            logger.warning("WS emit error en selección de taller: %s", e)

    return {
        "status": "ok",
        "message": f"Taller '{taller.nombre}' asignado a tu emergencia.",
        "taller": {"cod": taller.cod, "nombre": taller.nombre},
    }
