"""Lo que muestran las pantallas de Inicio (usuario y administrador): un resumen ya armado, sin lógica de pantalla."""
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from simultradia.domain.entities.prediccion_volatilidad_entity import EstadoCiclo, SenalVolatilidad
from simultradia.domain.entities.snapshot_entity import SnapshotPortafolio
from simultradia.domain.enums import TipoActivo, TipoOrden


# ------------------------------------------------------------------ usuario
@dataclass(frozen=True)
class PosicionInicio:
    """Una posición abierta con el nombre y el tipo de su activo (la tabla «Mis posiciones»)."""
    id_activo: int
    ticker: str
    nombre: str
    tipo: TipoActivo
    cantidad: Decimal
    precio_promedio: Decimal
    precio_actual: Optional[Decimal]         # None si el activo aún no tiene precio
    valor: Optional[Decimal]
    ganancia: Optional[Decimal]
    ganancia_pct: Optional[Decimal]
    stop_loss: Optional[Decimal]
    take_profit: Optional[Decimal]


@dataclass(frozen=True)
class GrupoReparto:
    """Una parte del patrimonio: el saldo (`tipo` None) o las posiciones de un tipo de activo."""
    tipo: Optional[TipoActivo]
    posiciones: int
    valor: Decimal
    porcentaje: Decimal


@dataclass(frozen=True)
class TotalPosiciones:
    valor: Decimal
    ganancia: Decimal
    ganancia_pct: Decimal
    sin_stop_loss: int


@dataclass(frozen=True)
class MovimientoMercado:
    """Un activo de «Mercado hoy», con las últimas velas de 1 h para su mini-gráfico."""
    id_activo: int
    ticker: str
    nombre: str
    variacion_pct: Decimal
    cierres: List[float]


@dataclass(frozen=True)
class ResumenInicioUsuario:
    moneda: str
    capital_inicial: Decimal
    patrimonio: Decimal
    rentabilidad_pct: Decimal
    saldo_disponible: Decimal
    resultado_24h: Decimal                   # lo que cambió el patrimonio en las últimas 24 h
    resultado_24h_pct: Decimal
    pnl_no_realizado: Decimal
    pnl_realizado: Decimal
    puntos: List[SnapshotPortafolio]         # la curva (la misma de Portafolio)
    caidas: List[float]
    posiciones: List[PosicionInicio]
    total: TotalPosiciones
    reparto: List[GrupoReparto]
    hay_modelo: bool                         # hay un modelo de volatilidad activo
    predicciones: List[SenalVolatilidad]     # solo de los activos que tiene
    mercado: List[MovimientoMercado]
    actualizado_en: Optional[datetime]       # último precio recibido


# ------------------------------------------------------------ administrador
@dataclass(frozen=True)
class FuenteInicio:
    nombre: str
    estado: str                              # al_dia | atrasada | sin_datos | deshabilitada
    activos: int
    ultima_cotizacion: Optional[datetime]
    ritmo_segundos: Optional[int]            # cada cuánto debería llegar un precio


@dataclass(frozen=True)
class ProblemaActivo:
    ticker: str
    nombre: str
    fuente: str
    problema: str


@dataclass(frozen=True)
class ComparacionModelo:
    """Lo que midió el modelo al entrenarse contra lo que pasa en vivo (None = todavía no se puede medir)."""
    version: str
    entrenado_en: Optional[datetime]
    mejora_prueba: float
    nivel_prueba: float
    mejora_vivo: Optional[float]
    nivel_vivo: Optional[float]
    intervalo_vivo: Optional[float]
    veredicto: str                           # sin_datos | parecido | peor


@dataclass(frozen=True)
class UsoSimulador:
    usuarios_activos: int
    entraron: int                            # en las últimas 24 h
    sin_entrar: int                          # más de 30 días sin entrar
    registrados: int                         # en las últimas 24 h
    ordenes_ejecutadas: int
    ordenes_rechazadas: int
    ordenes_por_tipo: List[Tuple[TipoOrden, int]] = field(default_factory=list)
    motivos_rechazo: List[Tuple[str, int]] = field(default_factory=list)
    activos_mas_operados: List[Tuple[str, int]] = field(default_factory=list)
    sesiones_replay: int = 0
    backtests: int = 0


@dataclass(frozen=True)
class Almacenamiento:
    bytes_base: Optional[int]
    fotos_patrimonio: int
    velas_por_intervalo: Dict[str, int]


@dataclass(frozen=True)
class ResumenInicioAdmin:
    ultima_cotizacion: Optional[datetime]
    ultima_foto: Optional[datetime]
    worker_en_marcha: bool
    ordenes_vigiladas: int                   # órdenes límite pendientes
    posiciones_protegidas: int               # posiciones con stop-loss o take-profit
    fuentes: List[FuenteInicio]
    activos_habilitados: int
    activos_con_precio: int
    problemas: List[ProblemaActivo]
    modelo: Optional[ComparacionModelo]
    ciclo: EstadoCiclo
    usuarios_total: int
    usuarios_activos: int
    usuarios_desactivados: int
    usuarios_nuevos: int                     # en los últimos 7 días
    uso: UsoSimulador
    almacenamiento: Almacenamiento

    @property
    def fuentes_habilitadas(self) -> int:
        return sum(1 for f in self.fuentes if f.estado != "deshabilitada")

    @property
    def fuentes_al_dia(self) -> int:
        return sum(1 for f in self.fuentes if f.estado == "al_dia")
