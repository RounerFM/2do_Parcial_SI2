"""
Dependencias de autenticación y multi-tenant reutilizables.
"""
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional

from app.core.database import get_db
from app.core.security import decode_access_token
from app.core.context import set_user_context, set_tenant_context

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
):
    """
    Decodifica el JWT y retorna el payload completo.
    También inyecta user_id y tenant_id en el contexto de la request.
    """
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="No se pudo validar las credenciales",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
        sub = payload.get("sub")
        if not sub:
            raise credentials_exc

        try:
            user_id = int(sub)
            payload["user_id"] = user_id
            set_user_context(user_id)
        except (ValueError, TypeError):
            raise credentials_exc

        # Inyectar tenant_id en el contexto de la request
        tenant_id = payload.get("tenant_id")
        if tenant_id is not None:
            set_tenant_context(int(tenant_id))

        return payload
    except JWTError:
        raise credentials_exc
    except HTTPException:
        raise
    except Exception:
        raise credentials_exc


def require_role(*roles: str):
    """
    Restringe el acceso por rol.
    Uso: Depends(require_role("admin", "admin_plataforma"))
    """
    async def _check(current=Depends(get_current_user)):
        if current.get("role") not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tiene permisos para realizar esta acción",
            )
        return current
    return _check


def get_tenant_id(current=Depends(get_current_user)) -> Optional[int]:
    """
    Retorna el tenant_id del usuario autenticado.
    admin_plataforma puede pasar tenant_id=None (acceso a todos los tenants).
    """
    return current.get("tenant_id")


def require_tenant_access(current=Depends(get_current_user)):
    """
    Garantiza que el usuario tenga un tenant asignado.
    admin_plataforma puede ver todos los tenants (no se restringe).
    """
    role = current.get("role")
    if role == "admin_plataforma":
        return current  # acceso total

    tenant_id = current.get("tenant_id")
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Su cuenta no tiene un tenant asignado.",
        )
    return current


def require_admin_or_platform(current=Depends(get_current_user)):
    """Solo admin_tenant y admin_plataforma pueden acceder."""
    role = current.get("role")
    if role not in ("admin", "admin_plataforma"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo administradores pueden acceder a este recurso.",
        )
    return current
