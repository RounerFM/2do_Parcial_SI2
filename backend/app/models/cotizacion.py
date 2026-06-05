from sqlalchemy import Column, Integer, String, Numeric, ForeignKey, DateTime, JSON, func
from sqlalchemy.orm import relationship
from app.core.database import Base


class Cotizacion(Base):
    """
    El taller envía una cotización detallada al cliente.
    El cliente puede aceptar o rechazar antes de confirmar el servicio.
    """
    __tablename__ = "cotizacion"

    id = Column(Integer, primary_key=True, index=True)
    emergencia_id = Column(Integer, ForeignKey("emergencia.id"), nullable=False, index=True)

    # Desglose de ítems: [{"descripcion": "Cambio batería", "precio": 150.00}, ...]
    items = Column(JSON, nullable=False, default=list)
    monto_total = Column(Numeric(18, 2), nullable=False)
    tiempo_estimado_min = Column(Integer, nullable=True)
    notas = Column(String(500), nullable=True)

    # Estado: "pendiente" | "aceptada" | "rechazada"
    estado = Column(String(20), nullable=False, server_default="pendiente", default="pendiente")

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), nullable=True)

    # Multi-tenant
    tenant_id = Column(Integer, ForeignKey("tenant.id"), nullable=True, index=True)

    # Relaciones
    emergencia = relationship("Emergencia", back_populates="cotizacion")
