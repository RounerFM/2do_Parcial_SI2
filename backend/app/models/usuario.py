from sqlalchemy import Column, Integer, String, ForeignKey
from sqlalchemy.orm import relationship
from app.core.database import Base


class Usuario(Base):
    __tablename__ = "usuario"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(255), nullable=False)
    apellido = Column(String(255), nullable=False)
    correo = Column(String(255), nullable=False, unique=True, index=True)
    contrasena = Column("contraseña", String(255), nullable=False)
    estado = Column(String(20), nullable=False, server_default="ACTIVO", default="ACTIVO")
    fcm_token = Column(String(512), nullable=True)
    idTaller = Column(String(10), ForeignKey("taller.cod"), nullable=True, index=True)

    # Multi-tenant: "admin_tenant" | "admin_plataforma"
    rol = Column(String(30), nullable=False, server_default="admin_tenant", default="admin_tenant")
    tenant_id = Column(Integer, ForeignKey("tenant.id"), nullable=True, index=True)

    # Relaciones
    taller = relationship("Taller", back_populates="usuarios", foreign_keys=[idTaller])
    tenant = relationship("Tenant", back_populates="usuarios")
