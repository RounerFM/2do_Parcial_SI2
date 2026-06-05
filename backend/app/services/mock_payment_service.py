"""
Módulo 7 — Mock Payment Gateway
Simula el flujo completo de pagos sin depender de Stripe ni credenciales externas.
Flujo: crear_orden → pagar → confirmar → registro en BD
"""
import hashlib
import time
import random
import logging
from decimal import Decimal
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi import HTTPException

from app.models.pago import Pago
from app.models.emergencia import Emergencia
from app.models.historial_estado import HistorialEstado
from app.models.estado import Estado

logger = logging.getLogger(__name__)


def _generate_transaction_id(order_id: str) -> str:
    """Genera un ID de transacción determinista y legible."""
    raw = f"MOCK-{order_id}-{int(time.time())}"
    digest = hashlib.sha256(raw.encode()).hexdigest()[:12].upper()
    return f"MOCK-TXN-{digest}"


def _simulate_gateway_response(monto: float) -> dict:
    """
    Simula la respuesta de una pasarela de pagos.
    Falla el 5% de las veces para probar manejo de errores.
    """
    # Simular latencia (en producción esto sería una llamada HTTP)
    fail_rate = 0.05
    if random.random() < fail_rate:
        return {"success": False, "error": "Fondos insuficientes (simulado)"}

    return {
        "success": True,
        "gateway": "MockGateway v1.0",
        "amount_charged": monto,
        "currency": "USD",
        "timestamp": int(time.time()),
    }


class MockPaymentService:

    @staticmethod
    async def crear_orden(
        emergencia_id: int,
        cliente_id: int,
        tenant_id: Optional[int],
        db: AsyncSession,
    ) -> dict:
        """
        Paso 1: Crear orden de pago a partir de la cotización o monto del servicio.
        Retorna el order_id para usar en el siguiente paso.
        """
        # Buscar pago existente
        pago_res = await db.execute(
            select(Pago).where(
                Pago.emergencia_id == emergencia_id,
                Pago.cliente_id == cliente_id,
            )
        )
        pago = pago_res.scalar_one_or_none()

        if not pago:
            # Buscar cotización aprobada
            from app.models.cotizacion import Cotizacion
            cot_res = await db.execute(
                select(Cotizacion).where(
                    Cotizacion.emergencia_id == emergencia_id,
                    Cotizacion.estado == "aceptada",
                )
            )
            cot = cot_res.scalar_one_or_none()
            monto = float(cot.monto_total) if cot else 0.0

            pago = Pago(
                cliente_id=cliente_id,
                emergencia_id=emergencia_id,
                monto=Decimal(str(monto)),
                monto_comision=Decimal(str(monto * 0.10)),
                estado="PENDIENTE",
                gateway_usado="mock",
                tenant_id=tenant_id,
            )
            db.add(pago)
            await db.flush()

        order_id = f"ORDER-{emergencia_id}-{cliente_id}"
        logger.info("Orden creada: %s monto=%.2f", order_id, float(pago.monto))

        return {
            "order_id": order_id,
            "pago_id": pago.id,
            "monto": float(pago.monto),
            "monto_comision": float(pago.monto_comision),
            "currency": "USD",
            "status": "pending",
            "gateway": "MockGateway v1.0",
        }

    @staticmethod
    async def procesar_pago(
        pago_id: int,
        metodo_pago: str,
        db: AsyncSession,
    ) -> dict:
        """
        Paso 2: Procesar el pago (simula la transacción con la pasarela).
        metodo_pago: "tarjeta_credito" | "tarjeta_debito" | "efectivo"
        """
        pago_res = await db.execute(select(Pago).where(Pago.id == pago_id))
        pago = pago_res.scalar_one_or_none()
        if not pago:
            raise HTTPException(status_code=404, detail="Pago no encontrado.")
        if pago.estado == "COMPLETADO":
            return {"status": "already_paid", "transaction_id": pago.mock_transaction_id}

        # Simular respuesta del gateway
        gateway_resp = _simulate_gateway_response(float(pago.monto))
        if not gateway_resp["success"]:
            pago.estado = "FALLIDO"
            await db.commit()
            raise HTTPException(status_code=402, detail=gateway_resp["error"])

        # Generar ID de transacción
        transaction_id = _generate_transaction_id(str(pago_id))
        pago.mock_transaction_id = transaction_id
        pago.metodo_pago_id = metodo_pago
        pago.estado = "PROCESANDO"
        pago.gateway_usado = "mock"
        await db.commit()

        logger.info("Pago procesado: txn=%s pago_id=%d", transaction_id, pago_id)
        return {
            "status": "processing",
            "transaction_id": transaction_id,
            "pago_id": pago_id,
            "gateway_response": gateway_resp,
        }

    @staticmethod
    async def confirmar_pago(
        transaction_id: str,
        db: AsyncSession,
    ) -> dict:
        """
        Paso 3: Confirmar pago y registrar en BD.
        En producción esto vendría del webhook de la pasarela.
        """
        pago_res = await db.execute(
            select(Pago).where(Pago.mock_transaction_id == transaction_id)
        )
        pago = pago_res.scalar_one_or_none()
        if not pago:
            raise HTTPException(status_code=404, detail="Transacción no encontrada.")
        if pago.estado == "COMPLETADO":
            return {"status": "already_confirmed"}

        pago.estado = "COMPLETADO"
        await db.flush()

        # Emitir evento WebSocket al cliente
        from app.core.socket_manager import manager
        from app.schemas.ws_events import WSEvent
        if pago.tenant_id:
            try:
                emergencia_res = await db.execute(
                    select(Emergencia).where(Emergencia.id == pago.emergencia_id)
                )
                em = emergencia_res.scalar_one_or_none()
                if em:
                    await manager.publish_to_incident(
                        pago.tenant_id,
                        pago.emergencia_id,
                        WSEvent.PAGO_CONFIRMADO,
                        {
                            "pago_id": pago.id,
                            "monto": float(pago.monto),
                            "transaction_id": transaction_id,
                        },
                    )
            except Exception as e:
                logger.warning("WS emit error en confirmar_pago: %s", e)

        await db.commit()
        logger.info("Pago confirmado: txn=%s", transaction_id)

        return {
            "status": "confirmed",
            "pago_id": pago.id,
            "transaction_id": transaction_id,
            "monto_total": float(pago.monto),
            "monto_comision": float(pago.monto_comision),
            "monto_taller": float(pago.monto - pago.monto_comision),
        }
