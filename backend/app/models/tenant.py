from sqlalchemy import Column, Integer, String, Boolean, DateTime, func
from sqlalchemy.orm import relationship
from app.core.database import Base


class Tenant(Base):
    """
    Representa una red/empresa de talleres (ej: 'Auxilio Norte', 'Mecánicos Express').
    Es la unidad de aislamiento lógico de datos en la plataforma.
    """
    __tablename__ = "tenant"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(255), nullable=False)
    slug = Column(String(100), nullable=False, unique=True, index=True)
    activo = Column(Boolean, default=True, server_default="true")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Relaciones
    talleres = relationship("Taller", back_populates="tenant")
    usuarios = relationship("Usuario", back_populates="tenant")
    clientes = relationship("Cliente", back_populates="tenant")
