from app.core.database import Base  # noqa: F401

# Multi-tenant (debe importarse primero para que otros modelos puedan referenciarla)
from app.models.tenant import Tenant                        # noqa: F401

from app.models.especialidad import Especialidad            # noqa: F401
from app.models.taller import Taller                        # noqa: F401
from app.models.tecnico import Tecnico                      # noqa: F401
from app.models.tecnico_especialidad import TecnicoEspecialidad # noqa: F401
from app.models.asignacion_especialidad import AsignacionEspecialidad  # noqa: F401
from app.models.prioridad import Prioridad                  # noqa: F401
from app.models.categoria_problema import CategoriaProblema # noqa: F401
from app.models.estado import Estado                        # noqa: F401
from app.models.cliente import Cliente                      # noqa: F401
from app.models.vehiculo import Vehiculo                    # noqa: F401
from app.models.pago import Pago                            # noqa: F401
from app.models.emergencia import Emergencia                # noqa: F401
from app.models.cotizacion import Cotizacion                # noqa: F401
from app.models.resumen_ia import ResumenIA                 # noqa: F401
from app.models.historial_estado import HistorialEstado     # noqa: F401
from app.models.evidencia import Evidencia                  # noqa: F401
from app.models.usuario import Usuario                      # noqa: F401
from app.models.asignacion_tecnico_emergencia import AsignacionTecnicoEmergencia # noqa: F401
from app.models.fcm_token import FCMToken                   # noqa: F401
from app.models.metodo_pago import MetodoPago               # noqa: F401
from app.models.bitacora import Bitacora                    # noqa: F401
from app.models.mensaje_chat import MensajeChat             # noqa: F401
