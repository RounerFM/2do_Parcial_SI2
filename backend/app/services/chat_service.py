"""
Chat en tiempo real entre cliente y taller durante el servicio activo.
Usa el mismo canal WebSocket del Módulo 3, aislado por incidente_id + tenant_id.
"""
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi import HTTPException

from app.models.mensaje_chat import MensajeChat
from app.models.emergencia import Emergencia
from app.models.taller import Taller
from app.models.tecnico import Tecnico
from app.schemas.chat import MensajeChatCreate
from app.core.socket_manager import manager
from app.schemas.ws_events import WSEvent

logger = logging.getLogger(__name__)


async def enviar_mensaje(
    emergencia_id: int,
    data: MensajeChatCreate,
    remitente_id: int,
    rol: str,
    db: AsyncSession,
):
    # 1. Verificar emergencia
    res = await db.execute(select(Emergencia).where(Emergencia.id == emergencia_id))
    emergencia = res.scalar_one_or_none()
    if not emergencia:
        raise HTTPException(status_code=404, detail="Emergencia no encontrada")

    if emergencia.idEstado in [7, 8]:
        raise HTTPException(status_code=403, detail="El chat ha finalizado para esta emergencia")

    # 2. Verificar permiso del remitente
    if rol == "cliente":
        if emergencia.idCliente != remitente_id:
            raise HTTPException(status_code=403, detail="No tienes permiso para este chat")
    elif rol in ("tecnico", "admin", "admin_tenant"):
        if not emergencia.idTaller:
            raise HTTPException(status_code=403, detail="Esta emergencia aún no ha sido asignada a un taller")
        if rol == "tecnico":
            t_check = await db.execute(select(Tecnico).where(Tecnico.id == remitente_id))
            tecnico = t_check.scalar_one_or_none()
            if not tecnico or tecnico.idTaller != emergencia.idTaller:
                raise HTTPException(status_code=403, detail="No perteneces al taller asignado")
        elif rol in ("admin", "admin_tenant"):
            a_check = await db.execute(select(Taller).where(Taller.id_admin == remitente_id))
            taller_obj = a_check.scalar_one_or_none()
            if not taller_obj or taller_obj.cod != emergencia.idTaller:
                raise HTTPException(status_code=403, detail="No eres el administrador del taller asignado")

    # 3. Guardar mensaje en BD
    mensaje = MensajeChat(
        idEmergencia=emergencia_id,
        remitente_id=remitente_id,
        rol_remitente=rol,
        contenido=data.contenido,
        imagen_url=data.imagen_url,
        audio_url=data.audio_url,
        tenant_id=emergencia.tenant_id,
    )
    db.add(mensaje)
    await db.flush()

    # 4. Difundir por WebSocket al canal del incidente (Redis Pub/Sub)
    msg_payload = {
        "id": mensaje.id,
        "emergencia_id": emergencia_id,
        "remitente_id": remitente_id,
        "rol_remitente": rol,
        "contenido": mensaje.contenido,
        "imagen_url": mensaje.imagen_url,
        "audio_url": mensaje.audio_url,
        "fecha_envio": mensaje.fecha_envio.isoformat() if mensaje.fecha_envio else None,
    }

    if emergencia.tenant_id:
        try:
            await manager.publish_to_incident(
                emergencia.tenant_id,
                emergencia_id,
                WSEvent.NUEVO_MENSAJE,
                msg_payload,
            )
        except Exception as ws_err:
            logger.warning("WS emit error en chat: %s", ws_err)
    else:
        # Fallback legado si no hay tenant
        await manager.send_personal_message(msg_payload, str(emergencia.idCliente))
        if emergencia.idTaller:
            await manager.send_personal_message(msg_payload, str(emergencia.idTaller))

    # 5. Notificación push al destinatario
    if rol != "cliente":
        try:
            from app.services.notification_service import NotificationService
            t_res = await db.execute(select(Taller).where(Taller.cod == emergencia.idTaller))
            taller_obj = t_res.scalar_one_or_none()
            nombre_remitente = taller_obj.nombre if taller_obj else "Taller Mecánico"
            cuerpo = data.contenido or "Foto recibida"
            await NotificationService.enviar_notificacion_usuario(
                db=db, user_id=emergencia.idCliente,
                titulo=nombre_remitente, cuerpo=cuerpo,
                data={"emergencia_id": emergencia_id, "tipo": "chat"},
            )
        except Exception as e:
            logger.warning("Push notification error en chat: %s", e)

    await db.commit()
    await db.refresh(mensaje)
    return mensaje


async def obtener_historial(emergencia_id: int, db: AsyncSession):
    res = await db.execute(
        select(MensajeChat)
        .where(MensajeChat.idEmergencia == emergencia_id)
        .order_by(MensajeChat.fecha_envio.asc())
    )
    return res.scalars().all()


async def enviar_notificacion_push(user_id: int, title: str, body: str, data: dict):
    """Helper para enviar push notifications (compatibilidad con código legacy)."""
    pass
