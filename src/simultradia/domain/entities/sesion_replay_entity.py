"""Una sesión de Replay: repasar un rango pasado de un activo, vela a vela (espejo de la tabla sesiones_replay)."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional

from simultradia.domain.enums import IntervaloVela, TipoActivo

EN_CURSO = "en_curso"
FINALIZADA = "finalizada"


@dataclass(frozen=True)
class ResumenSesion:
    """Cómo terminó una sesión, guardado en su propia fila para listar el historial sin recalcular nada."""
    capital_inicial: Decimal
    patrimonio_final: Decimal
    rentabilidad_pct: Decimal
    buscar_mantener_pct: Optional[Decimal]
    caida_maxima_pct: Decimal            # 0 o negativo
    total_operaciones: int
    operaciones_ganadoras: int


@dataclass
class SesionReplay:
    id_usuario: int
    id_cuenta: int                    # cuenta propia de la sesión (es_replay): no se mezcla con la de verdad
    id_activo: int
    intervalo: IntervaloVela
    fecha_inicio: datetime            # primer instante del rango (UTC)
    fecha_fin: datetime               # primer instante DESPUÉS del rango (UTC, excluido)
    momento_actual: datetime          # inicio de la última vela ya revelada; lo posterior no se ve
    estado: str = EN_CURSO
    id_sesion: Optional[int] = None
    creada_en: Optional[datetime] = None
    finalizada_en: Optional[datetime] = None
    ticker: Optional[str] = None      # estos cuatro solo vienen al leer la sesión
    nombre_activo: Optional[str] = None
    moneda: Optional[str] = None
    tipo_activo: Optional[TipoActivo] = None
    resumen: Optional[ResumenSesion] = None      # solo en las sesiones terminadas (y no en las muy antiguas)
