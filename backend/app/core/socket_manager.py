"""
WebSocket Manager con Redis Pub/Sub.
Permite escalar horizontalmente: múltiples instancias del backend
comparten el estado de conexiones a través de Redis.

Canal por incidente: "ws:{tenant_id}:{incidente_id}"
Canal global de tenant:  "ws:{tenant_id}:*"
"""
import asyncio
import json
import logging
from typing import Dict, List, Optional

import redis.asyncio as aioredis
from fastapi import WebSocket

from app.core.config import settings

logger = logging.getLogger(__name__)


class ConnectionManager:
    """
    Gestiona conexiones WebSocket locales y distribuye mensajes
    entre instancias usando Redis Pub/Sub.
    """

    def __init__(self):
        # Conexiones locales: canal → lista de websockets
        self._connections: Dict[str, List[WebSocket]] = {}
        self._redis: Optional[aioredis.Redis] = None
        self._pubsub: Optional[aioredis.client.PubSub] = None
        self._listener_task: Optional[asyncio.Task] = None

    # ─── Gestión de Redis ─────────────────────────────────────────

    async def _get_redis(self) -> aioredis.Redis:
        if self._redis is None:
            self._redis = aioredis.from_url(
                settings.REDIS_URL,
                encoding="utf-8",
                decode_responses=True,
            )
        return self._redis

    async def start_listener(self):
        """Inicia el listener de Redis Pub/Sub en background."""
        if self._listener_task and not self._listener_task.done():
            return
        self._listener_task = asyncio.create_task(self._redis_listener())

    async def _redis_listener(self):
        """Escucha mensajes de Redis y los reenvía a los WS locales."""
        try:
            r = await self._get_redis()
            self._pubsub = r.pubsub()
            # Suscribirse a todos los canales ws:*
            await self._pubsub.psubscribe("ws:*")
            logger.info("Redis Pub/Sub listener iniciado")

            async for message in self._pubsub.listen():
                if message["type"] not in ("pmessage", "message"):
                    continue
                channel = message.get("channel", "")
                data = message.get("data", "")
                await self._dispatch_locally(channel, data)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error("Redis listener error: %s", e, exc_info=True)

    async def _dispatch_locally(self, channel: str, data: str):
        """Envía el mensaje a todos los WebSockets locales suscritos al canal."""
        connections = self._connections.get(channel, [])
        dead: List[WebSocket] = []
        for ws in connections:
            try:
                await ws.send_text(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            connections.remove(ws)

    # ─── Canales ─────────────────────────────────────────────────

    @staticmethod
    def incident_channel(tenant_id: int, incident_id: int) -> str:
        return f"ws:{tenant_id}:{incident_id}"

    @staticmethod
    def tenant_channel(tenant_id: int) -> str:
        return f"ws:{tenant_id}:broadcast"

    @staticmethod
    def user_channel(tenant_id: int, user_id: int) -> str:
        return f"ws:{tenant_id}:user:{user_id}"

    # ─── Conectar / Desconectar ───────────────────────────────────

    async def connect(self, websocket: WebSocket, channel: str):
        await websocket.accept()
        if channel not in self._connections:
            self._connections[channel] = []
        self._connections[channel].append(websocket)
        logger.debug("WS conectado: canal=%s total=%d", channel, len(self._connections[channel]))
        await self.start_listener()

    def disconnect(self, websocket: WebSocket, channel: str):
        if channel in self._connections:
            try:
                self._connections[channel].remove(websocket)
            except ValueError:
                pass
            if not self._connections[channel]:
                del self._connections[channel]

    # ─── Publicar ────────────────────────────────────────────────

    async def publish(self, channel: str, event: str, payload: dict):
        """Publica un evento en Redis → lo reciben TODAS las instancias del backend."""
        message = json.dumps({"event": event, "data": payload})
        try:
            r = await self._get_redis()
            await r.publish(channel, message)
        except Exception as e:
            logger.error("Redis publish error en canal %s: %s", channel, e)
            # Fallback: enviar solo a conexiones locales
            await self._dispatch_locally(channel, message)

    async def publish_to_incident(self, tenant_id: int, incident_id: int, event: str, payload: dict):
        channel = self.incident_channel(tenant_id, incident_id)
        await self.publish(channel, event, payload)

    async def publish_to_tenant(self, tenant_id: int, event: str, payload: dict):
        channel = self.tenant_channel(tenant_id)
        await self.publish(channel, event, payload)

    async def publish_to_user(self, tenant_id: int, user_id: int, event: str, payload: dict):
        channel = self.user_channel(tenant_id, user_id)
        await self.publish(channel, event, payload)

    # ─── Legado: broadcast directo (compatibilidad) ───────────────

    async def send_personal_message(self, message: dict, client_id: str):
        """Compatibilidad con código existente."""
        channel = f"ws:legacy:{client_id}"
        await self._dispatch_locally(channel, json.dumps(message))

    async def broadcast(self, message: dict):
        """Compatibilidad: broadcast a todas las conexiones locales."""
        data = json.dumps(message)
        for connections in list(self._connections.values()):
            for ws in connections:
                try:
                    await ws.send_text(data)
                except Exception:
                    pass


manager = ConnectionManager()
