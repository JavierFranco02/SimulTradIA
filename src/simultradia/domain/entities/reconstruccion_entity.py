"""Lo que entrega el análisis de una cuenta: qué le falta o está mal en su curva de Portafolio y cómo se calcula."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, List, Optional

from simultradia.domain.entities.snapshot_entity import SnapshotPortafolio

# Tipos de hallazgo
HUECO = "hueco"                          # un tramo largo sin fotos (el worker estuvo apagado)
FOTO_MALA = "foto_mala"                  # fotos que no cuadran con las operaciones, la auditoría o los precios de las velas
DINERO_A_MANO = "dinero_a_mano"          # un cambio de saldo que ninguna operación explica
CAPITAL_CAMBIADO = "capital_cambiado"    # el capital inicial de la cuenta se modificó
EJECUCION_SIN_SALDO = "ejecucion_sin_saldo"   # una operación que no movió el saldo
SALDO_DESFASADO = "saldo_desfasado"      # el saldo de hoy no es el que dicen las operaciones y la auditoría

# Estado de una cuenta (el peor que le toque)
SANA, HUECOS, SIN_FOTOS, NO_CUADRA = "sana", "huecos", "sin_fotos", "no_cuadra"
_DEL_DINERO = (DINERO_A_MANO, CAPITAL_CAMBIADO, EJECUCION_SIN_SALDO, SALDO_DESFASADO)


@dataclass(frozen=True)
class Hallazgo:
    tipo: str
    desde: datetime
    hasta: datetime                      # igual a `desde` en lo que pasa en un instante
    horas: int = 0                       # hueco: horas sin foto
    monto: Optional[Decimal] = None      # dinero a mano / capital / operación / desfase: cuánto
    fotos: int = 0                       # foto mala: cuántas seguidas
    guardado: Optional[Decimal] = None   # foto mala: patrimonio guardado en la primera del tramo...
    corregido: Optional[Decimal] = None  # ...y el que le corresponde según lo calculado
    estimado: bool = False               # dinero a mano: la fecha es una estimación (siembra de la auditoría)
    motivo: str = ""                     # foto mala: "saldo", "precio" o "saldo y precio"; dinero a mano o capital: quién lo hizo


@dataclass(frozen=True)
class AnalisisCuenta:
    id_cuenta: int
    email: str
    moneda: str
    capital_inicial: Decimal
    saldo_actual: Decimal
    dinero_a_mano: Decimal                       # suma de los cambios de saldo que ninguna operación explica
    con_operaciones: bool
    guardadas: int                               # fotos que hay realmente en la base
    inicio: datetime                             # cuándo se creó la cuenta
    ahora: datetime                              # el momento en que se hizo el análisis
    fotos: List[SnapshotPortafolio]              # la curva "como está hoy" (con el punto inicial si la primera foto llegó tarde)
    malas: List[SnapshotPortafolio]              # las fotos que no cuadran (tal como están guardadas)
    hallazgos: List[Hallazgo]
    calculadora: Any                             # domain/reglas/reconstruccion.Calculadora: calcula la curva en cualquier momento
    ultima_foto: Optional[datetime] = None

    def curva(self, desde: datetime, hasta: datetime, paso: timedelta) -> List[SnapshotPortafolio]:
        """Los puntos calculados entre `desde` y `hasta`, uno cada `paso`."""
        return self.calculadora.curva(desde, hasta, paso)

    def punto(self, momento: datetime) -> SnapshotPortafolio:
        """El patrimonio calculado en un momento."""
        return self.calculadora.punto(momento)

    @property
    def sin_fotos(self) -> bool:
        return self.guardadas == 0

    @property
    def horas_sin_foto(self) -> int:
        return sum(h.horas for h in self.hallazgos if h.tipo == HUECO)

    @property
    def tramos_sin_foto(self) -> int:
        return sum(1 for h in self.hallazgos if h.tipo == HUECO)

    @property
    def fotos_malas(self) -> int:
        return len(self.malas)

    @property
    def no_cuadra(self) -> bool:
        """El dinero no cuadra: hay un cambio a mano, de capital, una operación sin saldo o un saldo desfasado."""
        return any(h.tipo in _DEL_DINERO for h in self.hallazgos)

    @property
    def con_huecos(self) -> bool:
        return self.tramos_sin_foto > 0

    @property
    def estado(self) -> str:
        """El peor estado de la cuenta. Una cuenta puede tener varios problemas a la vez (no cuadra Y tiene huecos):
        eso lo dicen `no_cuadra`, `con_huecos`, `sin_fotos` y `fotos_malas`."""
        if self.no_cuadra:
            return NO_CUADRA
        if self.sin_fotos:
            return SIN_FOTOS
        if any(h.tipo in (HUECO, FOTO_MALA) for h in self.hallazgos):
            return HUECOS
        return SANA
