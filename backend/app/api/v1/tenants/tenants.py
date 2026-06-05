"""
Gestión de Tenants — solo accesible por admin_plataforma.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from typing import List, Optional

from app.core.database import get_db
from app.core.dependencies import require_role
from app.models.tenant import Tenant

router = APIRouter(prefix="/tenants", tags=["Tenants"])


class TenantCreate(BaseModel):
    nombre: str
    slug: str


class TenantOut(BaseModel):
    id: int
    nombre: str
    slug: str
    activo: bool

    class Config:
        from_attributes = True


@router.get("", response_model=List[TenantOut])
async def listar_tenants(
    db: AsyncSession = Depends(get_db),
    current=Depends(require_role("admin_plataforma")),
):
    """Lista todos los tenants (solo admin_plataforma)."""
    result = await db.execute(select(Tenant).order_by(Tenant.nombre))
    return result.scalars().all()


@router.post("", response_model=TenantOut, status_code=status.HTTP_201_CREATED)
async def crear_tenant(
    data: TenantCreate,
    db: AsyncSession = Depends(get_db),
    current=Depends(require_role("admin_plataforma")),
):
    """Crea un nuevo tenant (solo admin_plataforma)."""
    existing = await db.execute(select(Tenant).where(Tenant.slug == data.slug))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="El slug ya existe.")

    tenant = Tenant(nombre=data.nombre, slug=data.slug, activo=True)
    db.add(tenant)
    await db.commit()
    await db.refresh(tenant)
    return tenant


@router.patch("/{tenant_id}/toggle", response_model=TenantOut)
async def toggle_tenant(
    tenant_id: int,
    db: AsyncSession = Depends(get_db),
    current=Depends(require_role("admin_plataforma")),
):
    """Activa o desactiva un tenant."""
    result = await db.execute(select(Tenant).where(Tenant.id == tenant_id))
    tenant = result.scalar_one_or_none()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant no encontrado.")
    tenant.activo = not tenant.activo
    await db.commit()
    await db.refresh(tenant)
    return tenant
