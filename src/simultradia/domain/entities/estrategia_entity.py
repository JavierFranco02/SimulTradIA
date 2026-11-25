"""Una estrategia guardada por el usuario (espejo de la tabla estrategias)."""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from simultradia.domain.reglas.estrategia import ReglasEstrategia


@dataclass
class Estrategia:
    id_usuario: int
    nombre: str
    reglas: ReglasEstrategia
    id_estrategia: Optional[int] = None      # lo asigna PostgreSQL al insertar
    creada_en: Optional[datetime] = None
