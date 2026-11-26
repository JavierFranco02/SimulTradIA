"""Una sesión de Replay: repasar un rango pasado de un activo, vela a vela (espejo de la tabla sesiones_replay)."""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from simultradia.domain.enums import IntervaloVela

EN_CURSO = "en_curso"
FINALIZADA = "finalizada"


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
    ticker: Optional[str] = None      # estos tres solo vienen al leer la sesión
    nombre_activo: Optional[str] = None
    moneda: Optional[str] = None
