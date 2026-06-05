"""
KPIs Analítica Operacional — Módulo 4
Todos los KPIs usan queries SQL reales, sin datos mock.
Solo accesible para admin_tenant y admin_plataforma.
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from typing import Optional

from app.core.database import get_db
from app.core.dependencies import require_admin_or_platform, get_current_user

router = APIRouter(prefix="/analytics", tags=["Analytics — KPIs"])


def _tenant_filter(tenant_id: Optional[int], alias: str = "e") -> str:
    """Genera cláusula WHERE para filtro de tenant."""
    if tenant_id:
        return f" AND {alias}.tenant_id = :tenant_id "
    return " "


@router.get("/resumen")
async def kpi_resumen(
    db: AsyncSession = Depends(get_db),
    current=Depends(require_admin_or_platform),
):
    """KPIs globales del tenant: totales, promedios y tasas."""
    tenant_id = current.get("tenant_id")
    tenant_filter = _tenant_filter(tenant_id)
    params = {"tenant_id": tenant_id} if tenant_id else {}

    query = text(f"""
        SELECT
            COUNT(*)                                                     AS total_incidentes,
            COUNT(*) FILTER (WHERE est.nombre = 'FINALIZADA')            AS finalizados,
            COUNT(*) FILTER (WHERE est.nombre = 'CANCELADO')             AS cancelados,
            COUNT(*) FILTER (WHERE est.nombre NOT IN ('FINALIZADA','CANCELADO')) AS activos,
            ROUND(
                COUNT(*) FILTER (WHERE est.nombre = 'FINALIZADA')::numeric
                / NULLIF(COUNT(*),0) * 100, 1
            )                                                            AS tasa_finalizacion_pct,
            ROUND(AVG(
                EXTRACT(EPOCH FROM (
                    h_asig.fecha_cambio - h_ini.fecha_cambio
                )) / 60
            ) FILTER (WHERE h_asig.fecha_cambio IS NOT NULL), 1)        AS avg_min_asignacion,
            ROUND(AVG(
                EXTRACT(EPOCH FROM (
                    h_cam.fecha_cambio - h_asig.fecha_cambio
                )) / 60
            ) FILTER (WHERE h_cam.fecha_cambio IS NOT NULL), 1)         AS avg_min_llegada
        FROM emergencia e
        JOIN estado est ON e."idEstado" = est.id
        LEFT JOIN historial_estado h_ini  ON h_ini."idEmergencia" = e.id
            AND h_ini."idEstado" = (SELECT id FROM estado WHERE nombre = 'INICIADA' LIMIT 1)
        LEFT JOIN historial_estado h_asig ON h_asig."idEmergencia" = e.id
            AND h_asig."idEstado" = (SELECT id FROM estado WHERE nombre = 'ASIGNADO' LIMIT 1)
        LEFT JOIN historial_estado h_cam  ON h_cam."idEmergencia" = e.id
            AND h_cam."idEstado" = (SELECT id FROM estado WHERE nombre = 'EN_CAMINO' LIMIT 1)
        WHERE 1=1 {tenant_filter}
    """)
    row = (await db.execute(query, params)).mappings().one()
    return dict(row)


@router.get("/tiempo-asignacion")
async def kpi_tiempo_asignacion(
    db: AsyncSession = Depends(get_db),
    current=Depends(require_admin_or_platform),
):
    """Tiempo promedio entre reporte y taller asignado, agrupado por día."""
    tenant_id = current.get("tenant_id")
    params = {"tenant_id": tenant_id} if tenant_id else {}
    tenant_cond = "AND e.tenant_id = :tenant_id" if tenant_id else ""

    query = text(f"""
        SELECT
            e.fecha::text                                              AS dia,
            ROUND(AVG(
                EXTRACT(EPOCH FROM (h_asig.fecha_cambio - h_ini.fecha_cambio)) / 60
            ), 1)                                                      AS avg_min
        FROM emergencia e
        JOIN historial_estado h_ini  ON h_ini."idEmergencia" = e.id
        JOIN historial_estado h_asig ON h_asig."idEmergencia" = e.id
            AND h_asig."idEstado" = (SELECT id FROM estado WHERE nombre='ASIGNADO' LIMIT 1)
        WHERE h_ini."idEstado" = (SELECT id FROM estado WHERE nombre='INICIADA' LIMIT 1)
          {tenant_cond}
        GROUP BY e.fecha
        ORDER BY e.fecha DESC
        LIMIT 30
    """)
    rows = (await db.execute(query, params)).mappings().all()
    return [dict(r) for r in rows]


@router.get("/tiempo-llegada")
async def kpi_tiempo_llegada(
    db: AsyncSession = Depends(get_db),
    current=Depends(require_admin_or_platform),
):
    """Tiempo promedio entre asignación y llegada (EN_CAMINO → EN_ATENCION)."""
    tenant_id = current.get("tenant_id")
    params = {"tenant_id": tenant_id} if tenant_id else {}
    tenant_cond = "AND e.tenant_id = :tenant_id" if tenant_id else ""

    query = text(f"""
        SELECT
            t.nombre                                                   AS taller,
            ROUND(AVG(
                EXTRACT(EPOCH FROM (h_ate.fecha_cambio - h_cam.fecha_cambio)) / 60
            ), 1)                                                      AS avg_min_llegada
        FROM emergencia e
        JOIN taller t ON e."idTaller" = t.cod
        JOIN historial_estado h_cam ON h_cam."idEmergencia" = e.id
            AND h_cam."idEstado" = (SELECT id FROM estado WHERE nombre='EN_CAMINO' LIMIT 1)
        JOIN historial_estado h_ate ON h_ate."idEmergencia" = e.id
            AND h_ate."idEstado" = (SELECT id FROM estado WHERE nombre='EN_ATENCION' LIMIT 1)
        WHERE 1=1 {tenant_cond}
        GROUP BY t.nombre
        ORDER BY avg_min_llegada
        LIMIT 20
    """)
    rows = (await db.execute(query, params)).mappings().all()
    return [dict(r) for r in rows]


@router.get("/incidentes-por-tipo")
async def kpi_incidentes_por_tipo(
    db: AsyncSession = Depends(get_db),
    current=Depends(require_admin_or_platform),
):
    """Distribución de incidentes por categoría de problema."""
    tenant_id = current.get("tenant_id")
    params = {"tenant_id": tenant_id} if tenant_id else {}
    tenant_cond = "AND e.tenant_id = :tenant_id" if tenant_id else ""

    query = text(f"""
        SELECT
            cp.descripcion  AS categoria,
            COUNT(*)        AS total
        FROM emergencia e
        JOIN categoria_problema cp ON e."idCategoria" = cp.id
        WHERE 1=1 {tenant_cond}
        GROUP BY cp.descripcion
        ORDER BY total DESC
    """)
    rows = (await db.execute(query, params)).mappings().all()
    return [dict(r) for r in rows]


@router.get("/talleres-eficientes")
async def kpi_talleres_eficientes(
    db: AsyncSession = Depends(get_db),
    current=Depends(require_admin_or_platform),
):
    """Talleres ordenados por tiempo de respuesta promedio más bajo."""
    tenant_id = current.get("tenant_id")
    params = {"tenant_id": tenant_id} if tenant_id else {}
    tenant_cond = "AND e.tenant_id = :tenant_id" if tenant_id else ""

    query = text(f"""
        SELECT
            t.cod,
            t.nombre,
            COUNT(e.id)                                                 AS total_emergencias,
            ROUND(AVG(
                EXTRACT(EPOCH FROM (h_asig.fecha_cambio - h_ini.fecha_cambio)) / 60
            ), 1)                                                       AS avg_min_respuesta,
            ROUND(AVG(
                EXTRACT(EPOCH FROM (h_fin.fecha_cambio - h_asig.fecha_cambio)) / 60
            ), 1)                                                       AS avg_min_atencion
        FROM taller t
        JOIN emergencia e ON e."idTaller" = t.cod
        LEFT JOIN historial_estado h_ini  ON h_ini."idEmergencia" = e.id
            AND h_ini."idEstado"  = (SELECT id FROM estado WHERE nombre='INICIADA' LIMIT 1)
        LEFT JOIN historial_estado h_asig ON h_asig."idEmergencia" = e.id
            AND h_asig."idEstado" = (SELECT id FROM estado WHERE nombre='ASIGNADO' LIMIT 1)
        LEFT JOIN historial_estado h_fin  ON h_fin."idEmergencia" = e.id
            AND h_fin."idEstado"  = (SELECT id FROM estado WHERE nombre='FINALIZADA' LIMIT 1)
        WHERE 1=1 {tenant_cond}
        GROUP BY t.cod, t.nombre
        ORDER BY avg_min_respuesta NULLS LAST
        LIMIT 20
    """)
    rows = (await db.execute(query, params)).mappings().all()
    return [dict(r) for r in rows]


@router.get("/zonas-calor")
async def kpi_zonas_calor(
    db: AsyncSession = Depends(get_db),
    current=Depends(require_admin_or_platform),
):
    """Coordenadas GPS de incidentes para mapa de calor."""
    tenant_id = current.get("tenant_id")
    params = {"tenant_id": tenant_id} if tenant_id else {}
    tenant_cond = "AND e.tenant_id = :tenant_id" if tenant_id else ""

    query = text(f"""
        SELECT
            e.latitud,
            e.longitud,
            cp.descripcion  AS categoria,
            est.nombre      AS estado
        FROM emergencia e
        JOIN categoria_problema cp ON e."idCategoria" = cp.id
        JOIN estado est ON e."idEstado" = est.id
        WHERE e.latitud IS NOT NULL AND e.longitud IS NOT NULL
          {tenant_cond}
        LIMIT 500
    """)
    rows = (await db.execute(query, params)).mappings().all()
    return [dict(r) for r in rows]


@router.get("/cancelados")
async def kpi_cancelados(
    db: AsyncSession = Depends(get_db),
    current=Depends(require_admin_or_platform),
):
    """Incidentes cancelados con detalle de fecha y categoría."""
    tenant_id = current.get("tenant_id")
    params = {"tenant_id": tenant_id} if tenant_id else {}
    tenant_cond = "AND e.tenant_id = :tenant_id" if tenant_id else ""

    query = text(f"""
        SELECT
            e.id,
            e.descripcion,
            e.fecha::text,
            cp.descripcion  AS categoria
        FROM emergencia e
        JOIN categoria_problema cp ON e."idCategoria" = cp.id
        JOIN estado est ON e."idEstado" = est.id
        WHERE est.nombre = 'CANCELADO'
          {tenant_cond}
        ORDER BY e.fecha DESC
        LIMIT 100
    """)
    rows = (await db.execute(query, params)).mappings().all()
    return [dict(r) for r in rows]


@router.get("/sla")
async def kpi_sla(
    sla_minutos: int = Query(default=30, description="SLA objetivo en minutos desde reporte a asignación"),
    db: AsyncSession = Depends(get_db),
    current=Depends(require_admin_or_platform),
):
    """
    Nivel de cumplimiento SLA: porcentaje de incidentes asignados
    dentro del tiempo objetivo.
    """
    tenant_id = current.get("tenant_id")
    params = {"tenant_id": tenant_id, "sla_min": sla_minutos} if tenant_id else {"sla_min": sla_minutos}
    tenant_cond = "AND e.tenant_id = :tenant_id" if tenant_id else ""

    query = text(f"""
        WITH tiempos AS (
            SELECT
                e.id,
                EXTRACT(EPOCH FROM (h_asig.fecha_cambio - h_ini.fecha_cambio)) / 60 AS min_hasta_asignacion
            FROM emergencia e
            JOIN historial_estado h_ini  ON h_ini."idEmergencia" = e.id
                AND h_ini."idEstado"  = (SELECT id FROM estado WHERE nombre='INICIADA' LIMIT 1)
            JOIN historial_estado h_asig ON h_asig."idEmergencia" = e.id
                AND h_asig."idEstado" = (SELECT id FROM estado WHERE nombre='ASIGNADO' LIMIT 1)
            WHERE 1=1 {tenant_cond}
        )
        SELECT
            COUNT(*)                                                AS total_medidos,
            COUNT(*) FILTER (WHERE min_hasta_asignacion <= :sla_min) AS dentro_sla,
            COUNT(*) FILTER (WHERE min_hasta_asignacion > :sla_min)  AS fuera_sla,
            ROUND(
                COUNT(*) FILTER (WHERE min_hasta_asignacion <= :sla_min)::numeric
                / NULLIF(COUNT(*), 0) * 100, 1
            )                                                       AS cumplimiento_pct,
            ROUND(AVG(min_hasta_asignacion), 1)                     AS avg_min,
            :sla_min                                                AS sla_objetivo_min
        FROM tiempos
    """)
    row = (await db.execute(query, params)).mappings().one()
    return dict(row)
