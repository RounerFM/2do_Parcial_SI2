"""
Eventos WebSocket tipados para el sistema de tiempo real.
Todos los eventos siguen el formato: {"event": str, "data": dict}
"""

# ─── Tipos de evento ──────────────────────────────────────────────

class WSEvent:
    # Estado del incidente
    ESTADO_CAMBIO       = "estado_cambio"
    BUSCANDO_TALLER     = "buscando_taller"
    TALLER_ASIGNADO     = "taller_asignado"
    TALLER_ACEPTA       = "taller_acepta"
    TALLER_RECHAZA      = "taller_rechaza"
    EN_CAMINO           = "en_camino"
    EN_ATENCION         = "en_atencion"
    FINALIZADO          = "finalizado"
    CANCELADO           = "cancelado"

    # GPS tracking
    GPS_UPDATE          = "gps_update"

    # Chat
    NUEVO_MENSAJE       = "nuevo_mensaje"

    # Cotización
    COTIZACION_ENVIADA  = "cotizacion_enviada"
    COTIZACION_ACEPTADA = "cotizacion_aceptada"
    COTIZACION_RECHAZADA = "cotizacion_rechazada"

    # Pagos
    PAGO_CONFIRMADO     = "pago_confirmado"

    # Sistema
    PING                = "ping"
    PONG                = "pong"
    ERROR               = "error"


# ─── Estados del incidente (máquina de estados) ───────────────────

ESTADOS_INCIDENTE = [
    "pendiente",
    "buscando_taller",
    "taller_asignado",
    "en_camino",
    "en_atencion",
    "finalizado",
    "cancelado",
]

TRANSICIONES_VALIDAS = {
    "pendiente":        ["buscando_taller", "cancelado"],
    "buscando_taller":  ["taller_asignado", "cancelado"],
    "taller_asignado":  ["en_camino", "cancelado"],
    "en_camino":        ["en_atencion", "cancelado"],
    "en_atencion":      ["finalizado", "cancelado"],
    "finalizado":       [],
    "cancelado":        [],
}


def es_transicion_valida(estado_actual: str, nuevo_estado: str) -> bool:
    return nuevo_estado in TRANSICIONES_VALIDAS.get(estado_actual, [])
