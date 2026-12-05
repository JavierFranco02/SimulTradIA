"""Reglas puras de Portafolio: rentabilidad, exposición, cambio por periodo y estadísticas de las operaciones cerradas.

Python puro (sin BD, sin tkinter, sin red). Dinero con Decimal. Las métricas de la curva de capital
(caída máxima, volatilidad, Sharpe) están en `analisis/metricas.py`.

Operación cerrada = una VENTA (total o parcial). "Ganadora" = ganancia realizada mayor que 0.
"""
from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import List, Optional, Sequence

from simultradia.domain.entities.operacion_cerrada_entity import OperacionCerrada
from simultradia.domain.entities.snapshot_entity import SnapshotPortafolio
from simultradia.domain.reglas.operaciones import redondear_dinero

_CIEN = Decimal(100)
_PORCENTAJE = Decimal("0.0001")
_RATIO = Decimal("0.01")


def rentabilidad_pct(patrimonio: Decimal, capital_inicial: Decimal) -> Decimal:
    """Lo que se ganó o perdió respecto del capital inicial, en %."""
    if capital_inicial <= 0:
        return Decimal(0)
    return ((patrimonio - capital_inicial) / capital_inicial * _CIEN).quantize(_PORCENTAJE, rounding=ROUND_HALF_UP)


def exposicion_pct(valor_posiciones: Decimal, patrimonio: Decimal) -> Decimal:
    """Qué parte del patrimonio está invertida (el resto es saldo), en %."""
    if patrimonio <= 0:
        return Decimal(0)
    return (valor_posiciones / patrimonio * _CIEN).quantize(_PORCENTAJE, rounding=ROUND_HALF_UP)


def ganancia_pct(operacion: OperacionCerrada) -> Decimal:
    """Ganancia de la operación sobre lo que costó comprar lo vendido (sin contar comisiones), en %."""
    costo = operacion.precio_entrada * operacion.cantidad
    if costo <= 0:
        return Decimal(0)
    return (operacion.ganancia_realizada / costo * _CIEN).quantize(_PORCENTAJE, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class CambioPeriodo:
    ganancia: Decimal
    porcentaje: Decimal


def cambio_en_periodo(puntos: Sequence[SnapshotPortafolio], horas: Optional[int]) -> Optional[CambioPeriodo]:
    """Cuánto cambió el patrimonio en las últimas `horas` (contadas desde el último punto de la curva).
    Se compara con el último punto que ya existía al empezar el periodo; si la curva no llega tan atrás
    (cuenta nueva) devuelve None: mejor «—» que un número de un periodo más corto. `horas=None`: desde el
    primer punto. Como no se meten ni sacan fondos, la diferencia de patrimonio ES la ganancia."""
    if len(puntos) < 2:
        return None
    final = puntos[-1]
    if horas is None:
        base = puntos[0]
    else:
        corte = final.momento - timedelta(hours=horas)
        anteriores = [p for p in puntos if p.momento <= corte]
        if not anteriores:
            return None
        base = anteriores[-1]
    if base.patrimonio_total <= 0:
        return None
    ganancia = final.patrimonio_total - base.patrimonio_total
    return CambioPeriodo(ganancia, (ganancia / base.patrimonio_total * _CIEN).quantize(
        _PORCENTAJE, rounding=ROUND_HALF_UP))


def racha_actual(operaciones: Sequence[OperacionCerrada]) -> int:
    """Operaciones seguidas con el mismo resultado, contando desde la MÁS NUEVA (la lista viene así):
    positivo = ganadoras, negativo = perdedoras, 0 = sin operaciones o la última dio exactamente 0."""
    racha = 0
    for o in operaciones:
        signo = 1 if o.ganancia_realizada > 0 else -1 if o.ganancia_realizada < 0 else 0
        if signo == 0 or (racha != 0 and (signo > 0) != (racha > 0)):
            break
        racha += signo
    return racha


@dataclass(frozen=True)
class EstadisticasOperaciones:
    """Resumen de las operaciones cerradas. Lo que no se puede calcular (sin operaciones, sin pérdidas...) es None."""
    total: int
    ganadoras: int
    tasa_aciertos: Optional[Decimal]         # % de operaciones ganadoras
    factor_beneficio: Optional[Decimal]      # ganancias totales / pérdidas totales (mayor que 1: se gana más de lo que se pierde)
    ganancia_media: Optional[Decimal]        # promedio de las ganadoras
    perdida_media: Optional[Decimal]         # promedio de las perdedoras (negativo)
    por_operacion: Optional[Decimal]         # promedio de todas
    mejor: Optional[Decimal]
    peor: Optional[Decimal]
    ganancia_total: Decimal
    comisiones: Decimal                      # las de estas operaciones (entrada proporcional + salida)


def _media(valores: List[Decimal]) -> Optional[Decimal]:
    return redondear_dinero(sum(valores, Decimal(0)) / len(valores)) if valores else None


def estadisticas_operaciones(operaciones: Sequence[OperacionCerrada]) -> EstadisticasOperaciones:
    todas = [o.ganancia_realizada for o in operaciones]
    ganancias = [g for g in todas if g > 0]
    perdidas = [g for g in todas if g < 0]
    total = len(todas)
    suma_perdidas = sum(perdidas, Decimal(0))
    return EstadisticasOperaciones(
        total=total,
        ganadoras=len(ganancias),
        tasa_aciertos=(Decimal(len(ganancias)) / total * _CIEN).quantize(_PORCENTAJE, rounding=ROUND_HALF_UP)
        if total else None,
        factor_beneficio=(sum(ganancias, Decimal(0)) / -suma_perdidas).quantize(_RATIO, rounding=ROUND_HALF_UP)
        if perdidas else None,
        ganancia_media=_media(ganancias),
        perdida_media=_media(perdidas),
        por_operacion=_media(todas),
        mejor=max(todas) if todas else None,
        peor=min(todas) if todas else None,
        ganancia_total=sum(todas, Decimal(0)),
        comisiones=sum((o.comisiones for o in operaciones), Decimal(0)),
    )
