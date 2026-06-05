from contextvars import ContextVar
from typing import Optional

# Variables de contexto por request (thread-safe con asyncio)
user_id_ctx: ContextVar[Optional[int]] = ContextVar("user_id_ctx", default=None)
client_ip_ctx: ContextVar[Optional[str]] = ContextVar("client_ip_ctx", default=None)
tenant_id_ctx: ContextVar[Optional[int]] = ContextVar("tenant_id_ctx", default=None)


def set_user_context(user_id: Optional[int]):
    user_id_ctx.set(user_id)


def set_ip_context(ip: Optional[str]):
    client_ip_ctx.set(ip)


def set_tenant_context(tenant_id: Optional[int]):
    tenant_id_ctx.set(tenant_id)


def get_user_context() -> Optional[int]:
    return user_id_ctx.get()


def get_ip_context() -> Optional[str]:
    return client_ip_ctx.get()


def get_tenant_context() -> Optional[int]:
    return tenant_id_ctx.get()
