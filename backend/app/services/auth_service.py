"""
Servicio de Autenticación — CU01
Valida credenciales de Cliente o Técnico y retorna un JWT.
"""
import re
import random
import string
import logging

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.cliente import Cliente
from app.models.tecnico import Tecnico
from app.models.usuario import Usuario
from app.models.taller import Taller
from app.models.tenant import Tenant
from app.core.security import hash_password, verify_password, create_access_token
from app.schemas.auth import LoginRequest, TokenResponse, RegisterAdminRequest
from app.models.bitacora import Bitacora
from app.core.context import get_ip_context

logger = logging.getLogger(__name__)


def generate_workshop_code(name: str) -> str:
    clean_name = re.sub(r"[^A-Z0-9]", "", name.upper())
    base = clean_name[:6]
    random_suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=4))
    return base.ljust(6, "X")[:6] + random_suffix


def _slug_from_name(name: str) -> str:
    """Genera un slug URL-safe a partir del nombre."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:80]


async def _get_or_create_tenant(db: AsyncSession, nombre: str) -> Tenant:
    """Busca un tenant por slug o crea uno nuevo."""
    slug = _slug_from_name(nombre)
    result = await db.execute(select(Tenant).where(Tenant.slug == slug))
    tenant = result.scalar_one_or_none()
    if tenant:
        return tenant

    # Crear nuevo tenant
    tenant = Tenant(nombre=nombre, slug=slug, activo=True)
    db.add(tenant)
    await db.flush()
    return tenant


async def register_admin(data: RegisterAdminRequest, db: AsyncSession) -> Usuario:
    """Registra un nuevo administrador, su taller y crea el tenant asociado."""
    try:
        result = await db.execute(select(Usuario).where(Usuario.correo == data.correo))
        if result.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="El correo electrónico ya está registrado.",
            )

        # 1. Crear / recuperar Tenant a partir del nombre del taller
        tenant = await _get_or_create_tenant(db, data.nombre_taller)

        # 2. Crear el Taller
        workshop_cod = generate_workshop_code(data.nombre_taller)
        taller = Taller(
            cod=workshop_cod,
            nombre=data.nombre_taller,
            direccion=data.direccion_taller,
            latitud=data.latitud_taller,
            longitud=data.longitud_taller,
            estado="ACTIVO",
            tenant_id=tenant.id,
        )
        db.add(taller)
        await db.flush()

        # 3. Crear el Usuario Administrador
        usuario = Usuario(
            nombre=data.nombre,
            apellido=data.apellido,
            correo=data.correo,
            contrasena=hash_password(data.contrasena),
            estado="ACTIVO",
            idTaller=taller.cod,
            rol="admin_tenant",
            tenant_id=tenant.id,
        )
        db.add(usuario)
        await db.flush()

        taller.id_admin = usuario.id
        await db.commit()
        await db.refresh(usuario)
        logger.info("Admin registrado: %s en tenant %s", usuario.correo, tenant.slug)
        return usuario

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error en register_admin: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


async def login(data: LoginRequest, db: AsyncSession) -> TokenResponse:
    """Login para la aplicación móvil (Clientes y Técnicos)."""
    if data.rol == "cliente":
        result = await db.execute(select(Cliente).where(Cliente.correo == data.correo))
        user = result.scalar_one_or_none()
        if user is None or not verify_password(data.contrasena, user.contrasena):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciales inválidas")

        token = create_access_token(
            subject=user.id,
            extra_claims={"role": "cliente", "tenant_id": user.tenant_id},
        )
        db.add(Bitacora(
            idUsuario=None, accion="LOGIN", tabla="cliente",
            registro_id=str(user.id),
            detalles={"correo": user.correo, "rol": "cliente"},
            ip=get_ip_context(),
        ))
        return TokenResponse(access_token=token, rol="cliente", user_id=user.id, nombre=user.nombre)

    elif data.rol == "tecnico":
        result = await db.execute(select(Tecnico).where(Tecnico.correo == data.correo))
        user = result.scalar_one_or_none()
        if user is None or not verify_password(data.contrasena, user.contrasena):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciales inválidas")

        # Obtener tenant_id desde el taller del técnico
        tenant_id = None
        workshop_name = None
        if user.idTaller:
            w_res = await db.execute(select(Taller).where(Taller.cod == user.idTaller))
            taller = w_res.scalar_one_or_none()
            if taller:
                workshop_name = taller.nombre
                tenant_id = taller.tenant_id

        token = create_access_token(
            subject=user.id,
            extra_claims={"role": "tecnico", "taller": user.idTaller, "tenant_id": tenant_id},
        )
        db.add(Bitacora(
            idUsuario=None, accion="LOGIN", tabla="tecnico",
            registro_id=str(user.id),
            detalles={"correo": user.correo, "rol": "tecnico"},
            ip=get_ip_context(),
        ))
        return TokenResponse(
            access_token=token, rol="tecnico", user_id=user.id,
            nombre=user.nombre, cod_taller=user.idTaller, nombre_taller=workshop_name,
        )

    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rol inválido para login móvil. Use 'cliente' o 'tecnico'.",
        )


async def login_web(data: LoginRequest, db: AsyncSession) -> TokenResponse:
    """Login para la aplicación web (Administradores de Taller y de Plataforma)."""
    if data.rol not in ("admin", "admin_plataforma"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acceso denegado. Este portal es solo para administradores.",
        )

    result = await db.execute(select(Usuario).where(Usuario.correo == data.correo))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(data.contrasena, user.contrasena):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciales inválidas")

    role_in_token = user.rol if user.rol in ("admin_tenant", "admin_plataforma") else "admin"
    token = create_access_token(
        subject=user.id,
        extra_claims={
            "role": role_in_token,
            "taller": user.idTaller,
            "tenant_id": user.tenant_id,
        },
    )

    db.add(Bitacora(
        idUsuario=user.id, accion="LOGIN", tabla="usuario",
        registro_id=str(user.id),
        detalles={"correo": user.correo, "rol": role_in_token},
        ip=get_ip_context(),
    ))

    workshop_name = None
    if user.idTaller:
        w_res = await db.execute(select(Taller.nombre).where(Taller.cod == user.idTaller))
        workshop_name = w_res.scalar_one_or_none()

    return TokenResponse(
        access_token=token, rol=role_in_token, user_id=user.id,
        nombre=user.nombre, cod_taller=user.idTaller, nombre_taller=workshop_name,
    )
