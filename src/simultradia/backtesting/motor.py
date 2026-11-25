"""Motor de simulación del backtesting: recibe velas + reglas y devuelve operaciones y curva de capital.

Puro: sin BD ni interfaz. Usa las MISMAS reglas de dinero que Operar (`domain/reglas/operaciones.py`):
comisión, deslizamiento, precio promedio y ganancia salen de la misma implementación.

Cómo avanza, vela por vela (la señal NUNCA mira el futuro):
  1. La señal se evalúa al CIERRE de la vela i y la orden se ejecuta en la APERTURA de la vela i+1.
  2. Con una posición abierta se revisa, con el máximo y el mínimo de cada vela, si tocó el stop-loss o el take-profit.
     Si en una misma vela toca los dos, se supone que tocó primero el stop-loss (lo más prudente).
     Si la vela abre ya más allá del nivel (un hueco), se ejecuta a la apertura.
  3. El deslizamiento solo afecta a lo que se ejecuta «a lo que haya» (entrada, salida por señal, stop-loss),
     no al take-profit (igual que en Operar).
  4. Una posición a la vez, solo larga, sin apalancamiento. Si al terminar el periodo sigue abierta, se cierra al
     cierre de la última vela (motivo «fin del periodo»).
  5. «Comprar y mantener» compra en la apertura de la primera vela y vende al cierre de la última, con los mismos costos.
"""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import List, Optional, Sequence

from simultradia.backtesting.series import calcular_series, claves_usadas, senales
from simultradia.domain.entities.backtest_entity import OperacionSimulada, PuntoBacktest
from simultradia.domain.entities.posicion_entity import Posicion
from simultradia.domain.entities.vela_entity import Vela
from simultradia.domain.enums import LadoOrden, MotivoSalida
from simultradia.domain.reglas.estrategia import ReglasEstrategia
from simultradia.domain.reglas.operaciones import (
    aplicar_compra, aplicar_venta, calcular_compra, cantidad_maxima_compra, precio_de_ejecucion,
    redondear_dinero)

_PRECIO = Decimal(1).scaleb(-8)
_CIEN = Decimal(100)


@dataclass(frozen=True)
class Simulacion:
    puntos: List[PuntoBacktest]
    operaciones: List[OperacionSimulada]
    velas_invertidas: int            # en cuántas velas había una posición abierta


def simular(velas: Sequence[Vela], desde: int, reglas: ReglasEstrategia, capital: Decimal,
            comision_pct: Decimal, deslizamiento_pct: Decimal, id_activo: int = 0) -> Simulacion:
    """`velas` (de la más vieja a la más nueva) incluye historia ANTES del periodo para que los indicadores ya estén
    calculados; se opera desde la posición `desde`. Hace falta al menos 2 velas en el periodo."""
    n = len(velas)
    if not 0 <= desde < n - 1:
        raise ValueError("El periodo necesita al menos 2 velas.")
    series = calcular_series(velas, claves_usadas(reglas))
    quiere_comprar = senales(reglas.entrada, series, n)
    quiere_vender = senales(reglas.salida, series, n)
    compra, venta = LadoOrden.COMPRA, LadoOrden.VENTA

    # --- comprar y mantener
    precio_bh = precio_de_ejecucion(velas[desde].apertura, compra, deslizamiento_pct)
    cantidad_bh = cantidad_maxima_compra(capital, precio_bh, comision_pct)
    monto_bh, comision_bh = calcular_compra(cantidad_bh, precio_bh, comision_pct)
    efectivo_bh = capital - monto_bh - comision_bh
    posicion_bh = None
    if cantidad_bh > 0:
        posicion_bh = aplicar_compra(Posicion(0, id_activo, Decimal(0), Decimal(0), abierta_en=velas[desde].momento),
                                     cantidad_bh, precio_bh, comision_bh)

    # --- la estrategia
    efectivo = capital
    posicion: Optional[Posicion] = None
    stop: Optional[Decimal] = None
    take: Optional[Decimal] = None
    pendiente_compra = pendiente_venta = False
    operaciones: List[OperacionSimulada] = []
    puntos: List[PuntoBacktest] = []
    invertidas = 0

    def vender(precio_base: Decimal, con_deslizamiento: bool, momento, motivo: MotivoSalida) -> None:
        nonlocal efectivo, posicion, stop, take
        precio = precio_de_ejecucion(precio_base, venta, deslizamiento_pct) if con_deslizamiento else precio_base
        resultado = aplicar_venta(posicion, posicion.cantidad, precio, comision_pct, momento)
        efectivo += resultado.ingreso_neto
        operaciones.append(OperacionSimulada(resultado.operacion, motivo))
        posicion = stop = take = None

    for i in range(desde, n):
        v = velas[i]
        # 1. órdenes decididas al cierre de la vela anterior: se ejecutan a la apertura
        if pendiente_compra and posicion is None:
            precio = precio_de_ejecucion(v.apertura, compra, deslizamiento_pct)
            cantidad = cantidad_maxima_compra(redondear_dinero(efectivo * reglas.tamano_pct / _CIEN),
                                              precio, comision_pct)
            if cantidad > 0:
                monto, comision = calcular_compra(cantidad, precio, comision_pct)
                posicion = aplicar_compra(Posicion(0, id_activo, Decimal(0), Decimal(0), abierta_en=v.momento),
                                          cantidad, precio, comision)
                efectivo -= monto + comision
                entrada = posicion.precio_promedio_entrada
                if reglas.stop_loss_pct is not None:
                    stop = (entrada * (1 - reglas.stop_loss_pct / _CIEN)).quantize(_PRECIO, rounding=ROUND_HALF_UP)
                if reglas.take_profit_pct is not None:
                    take = (entrada * (1 + reglas.take_profit_pct / _CIEN)).quantize(_PRECIO, rounding=ROUND_HALF_UP)
        elif pendiente_venta and posicion is not None:
            vender(v.apertura, True, v.momento, MotivoSalida.SENAL)
        pendiente_compra = pendiente_venta = False

        # 2. protección dentro de la vela
        if posicion is not None:
            if stop is not None and v.minimo <= stop:
                vender(min(v.apertura, stop), True, v.momento, MotivoSalida.STOP_LOSS)
            elif take is not None and v.maximo >= take:
                vender(max(v.apertura, take), False, v.momento, MotivoSalida.TAKE_PROFIT)

        # 3. fin del periodo: se cierra lo que quede abierto
        ultima = i == n - 1
        if posicion is not None:
            invertidas += 1
            if ultima:
                vender(v.cierre, True, v.momento, MotivoSalida.FIN_DEL_PERIODO)

        # 4. la señal de esta vela se ejecutará en la siguiente
        if not ultima:
            if posicion is None:
                pendiente_compra = quiere_comprar[i]
            else:
                pendiente_venta = quiere_vender[i]

        # 5. foto de la vela
        capital_estrategia = efectivo if posicion is None else efectivo + posicion.cantidad * v.cierre
        if posicion_bh is None:
            capital_bh = efectivo_bh
        elif ultima:
            capital_bh = efectivo_bh + aplicar_venta(
                posicion_bh, posicion_bh.cantidad, precio_de_ejecucion(v.cierre, venta, deslizamiento_pct),
                comision_pct, v.momento).ingreso_neto
        else:
            capital_bh = efectivo_bh + posicion_bh.cantidad * v.cierre
        puntos.append(PuntoBacktest(v.momento, v.cierre, redondear_dinero(capital_estrategia),
                                    redondear_dinero(capital_bh)))
    return Simulacion(puntos, operaciones, invertidas)
