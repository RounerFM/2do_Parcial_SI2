"""
Módulo 7 — Endpoints Mock Payment Gateway
Flujo completo: crear_orden → pagar → confirmar → registro en BD
Funciona sin credenciales de Stripe.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import Optional

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_role
from app.services.mock_payment_service import MockPaymentService

router = APIRouter(prefix="/pagos/mock", tags=["Pagos — Mock Gateway"])


class CrearOrdenRequest(BaseModel):
    emergencia_id: int


class PagarRequest(BaseModel):
    pago_id: int
    metodo_pago: str = "tarjeta_credito"  # tarjeta_credito | tarjeta_debito | efectivo


class ConfirmarRequest(BaseModel):
    transaction_id: str


@router.post("/crear-orden")
async def crear_orden(
    data: CrearOrdenRequest,
    db: AsyncSession = Depends(get_db),
    current=Depends(require_role("cliente")),
):
    """
    Paso 1: Crea la orden de pago.
    Usa la cotización aceptada (si existe) o el monto del servicio finalizado.
    """
    return await MockPaymentService.crear_orden(
        emergencia_id=data.emergencia_id,
        cliente_id=current["user_id"],
        tenant_id=current.get("tenant_id"),
        db=db,
    )


@router.post("/pagar")
async def pagar(
    data: PagarRequest,
    db: AsyncSession = Depends(get_db),
    current=Depends(require_role("cliente")),
):
    """
    Paso 2: Procesa el pago contra el gateway simulado.
    Retorna transaction_id para usar en la confirmación.
    """
    return await MockPaymentService.procesar_pago(
        pago_id=data.pago_id,
        metodo_pago=data.metodo_pago,
        db=db,
    )


@router.post("/confirmar")
async def confirmar(
    data: ConfirmarRequest,
    db: AsyncSession = Depends(get_db),
    current=Depends(require_role("cliente")),
):
    """
    Paso 3: Confirma el pago y lo registra como COMPLETADO en la BD.
    En producción este endpoint sería llamado por el webhook de la pasarela.
    """
    return await MockPaymentService.confirmar_pago(
        transaction_id=data.transaction_id,
        db=db,
    )


@router.post("/webhook/mock")
async def mock_webhook(
    data: dict,
    db: AsyncSession = Depends(get_db),
):
    """
    Simula el webhook de la pasarela de pagos.
    En pruebas se puede llamar directamente para confirmar pagos.
    """
    transaction_id = data.get("transaction_id")
    if not transaction_id:
        raise HTTPException(status_code=400, detail="transaction_id requerido.")
    return await MockPaymentService.confirmar_pago(transaction_id=transaction_id, db=db)
