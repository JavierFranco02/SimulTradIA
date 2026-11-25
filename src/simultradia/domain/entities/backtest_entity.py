"""Lo que entrega un backtesting y lo que se guarda de él."""
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from simultradia.domain.entities.operacion_cerrada_entity import OperacionCerrada
from simultradia.domain.enums import MotivoSalida, TipoActivo
from simultradia.domain.reglas.estrategia import ReglasEstrategia
from simultradia.domain.reglas.portafolio import EstadisticasOperaciones


@dataclass(frozen=True)
class PuntoBacktest:
    """Una vela del periodo: el precio y el capital de la estrategia y de comprar y mantener al cerrarla."""
    momento: datetime                # inicio de la vela, en UTC
    cierre: Decimal
    capital: Decimal
    buy_hold: Decimal


@dataclass(frozen=True)
class OperacionSimulada:
    """Una venta simulada. `operacion.cerrada_en` es el inicio de la vela en que se ejecutó."""
    operacion: OperacionCerrada
    motivo: MotivoSalida


@dataclass(frozen=True)
class ResultadoBacktest:
    # lo que se pidió
    id_activo: int
    ticker: str
    nombre_activo: str
    moneda: str
    tipo: TipoActivo
    desde: date
    hasta: date
    capital_inicial: Decimal
    comision_pct: Decimal
    deslizamiento_pct: Decimal
    reglas: ReglasEstrategia
    # lo que se simuló
    puntos: List[PuntoBacktest]
    operaciones: List[OperacionSimulada]
    velas_invertidas: int
    # lo que se calcula de lo anterior
    capital_final: Decimal
    rentabilidad_pct: Decimal
    buy_hold_final: Decimal
    buy_hold_pct: Decimal
    caida_maxima: float              # en %, 0 o negativo
    caida_maxima_buy_hold: float
    volatilidad_anual: Optional[float]
    sharpe: Optional[float]
    tiempo_invertido_pct: float
    duracion_media_dias: Optional[float]
    estadisticas: EstadisticasOperaciones


@dataclass(frozen=True)
class BacktestGuardado:
    """Una fila de «Mis pruebas» (sin el detalle, que es pesado)."""
    id_backtest: int
    nombre: str
    ticker: str
    fecha_inicio: date
    fecha_fin: date
    rentabilidad_pct: Decimal
    rentabilidad_bh_pct: Decimal
    caida_maxima_pct: float
    num_operaciones: int
    creado_en: datetime
