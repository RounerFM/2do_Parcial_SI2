"""
WebSocket endpoints — aislados por tenant_id e incidente_id.

Rutas:
  /ws/incidente/{tenant_id}/{incidente_id}  → canal específico de incidente
  /ws/tenant/{tenant_id}                    → canal de broadcast del tenant
  /ws/user/{tenant_id}/{user_id}            → canal privado de usuario
"""
import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from jose import JWTError

from app.core.socket_manager import manager
from app.core.security import decode_access_token
from app.schemas.ws_events import WSEvent

router = APIRouter(tags=["Real-time — WebSockets"])
logger = logging.getLogger(__name__)


async def _authenticate_ws(token: str) -> dict | None:
    """Valida el JWT enviado en el handshake del WebSocket."""
    try:
        return decode_access_token(token)
    except (JWTError, Exception):
        return None


@router.websocket("/ws/incidente/{tenant_id}/{incidente_id}")
async def ws_incidente(
    websocket: WebSocket,
    tenant_id: int,
    incidente_id: int,
    token: str = Query(..., description="JWT de autenticación"),
):
    """
    Canal de tiempo real para un incidente específico.
    Clientes, técnicos y admins del mismo tenant pueden conectarse aquí.
    Eventos: cambios de estado, GPS, chat, cotización.
    """
    payload = await _authenticate_ws(token)
    if payload is None:
        await websocket.close(code=4001, reason="Token inválido")
        return

    # Verificar que el usuario pertenece al tenant (admin_plataforma siempre puede)
    role = payload.get("role")
    user_tenant = payload.get("tenant_id")
    if role != "admin_plataforma" and user_tenant != tenant_id:
        await websocket.close(code=4003, reason="Acceso denegado al tenant")
        return

    channel = manager.incident_channel(tenant_id, incidente_id)
    await manager.connect(websocket, channel)
    logger.info("WS incidente: tenant=%d incidente=%d user=%s", tenant_id, incidente_id, payload.get("sub"))

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue

            event = msg.get("event")

            # Heartbeat
            if event == WSEvent.PING:
                await websocket.send_text(json.dumps({"event": WSEvent.PONG}))
                continue

            # GPS update del técnico → reenviar a todos en el incidente
            if event == WSEvent.GPS_UPDATE and role == "tecnico":
                await manager.publish_to_incident(
                    tenant_id, incidente_id, WSEvent.GPS_UPDATE, msg.get("data", {})
                )
                continue

            # Mensaje de chat → reenviar a todos en el incidente
            if event == WSEvent.NUEVO_MENSAJE:
                await manager.publish_to_incident(
                    tenant_id, incidente_id, WSEvent.NUEVO_MENSAJE, msg.get("data", {})
                )

    except WebSocketDisconnect:
        manager.disconnect(websocket, channel)
        logger.debug("WS desconectado: canal=%s", channel)


@router.websocket("/ws/tenant/{tenant_id}")
async def ws_tenant_broadcast(
    websocket: WebSocket,
    tenant_id: int,
    token: str = Query(...),
):
    """
    Canal de broadcast del tenant. Útil para notificaciones globales
    como nuevas emergencias entrantes para admins/talleres.
    """
    payload = await _authenticate_ws(token)
    if payload is None:
        await websocket.close(code=4001, reason="Token inválido")
        return

    role = payload.get("role")
    user_tenant = payload.get("tenant_id")
    if role != "admin_plataforma" and user_tenant != tenant_id:
        await websocket.close(code=4003, reason="Acceso denegado al tenant")
        return

    channel = manager.tenant_channel(tenant_id)
    await manager.connect(websocket, channel)
    logger.info("WS tenant broadcast: tenant=%d user=%s", tenant_id, payload.get("sub"))

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
                if msg.get("event") == WSEvent.PING:
                    await websocket.send_text(json.dumps({"event": WSEvent.PONG}))
            except json.JSONDecodeError:
                pass
    except WebSocketDisconnect:
        manager.disconnect(websocket, channel)


@router.websocket("/ws/user/{tenant_id}/{user_id}")
async def ws_user(
    websocket: WebSocket,
    tenant_id: int,
    user_id: int,
    token: str = Query(...),
):
    """Canal privado de usuario para notificaciones personales."""
    payload = await _authenticate_ws(token)
    if payload is None:
        await websocket.close(code=4001, reason="Token inválido")
        return

    token_user_id = int(payload.get("sub", 0))
    role = payload.get("role")
    # Solo el propio usuario o admin_plataforma pueden conectarse
    if role != "admin_plataforma" and token_user_id != user_id:
        await websocket.close(code=4003, reason="Acceso denegado")
        return

    channel = manager.user_channel(tenant_id, user_id)
    await manager.connect(websocket, channel)

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
                if msg.get("event") == WSEvent.PING:
                    await websocket.send_text(json.dumps({"event": WSEvent.PONG}))
            except json.JSONDecodeError:
                pass
    except WebSocketDisconnect:
        manager.disconnect(websocket, channel)


# ─── Ruta legada (compatibilidad) ────────────────────────────────
@router.websocket("/ws/{client_id}")
async def ws_legacy(websocket: WebSocket, client_id: str):
    """Ruta legada — mantener por compatibilidad con clientes existentes."""
    channel = f"ws:legacy:{client_id}"
    await manager.connect(websocket, channel)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket, channel)
