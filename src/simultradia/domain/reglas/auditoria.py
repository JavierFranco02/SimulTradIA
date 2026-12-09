"""Siembra de la auditoría del dinero con el pasado (la usa scripts/sembrar_auditoria.py, una sola vez por cuenta).

Python puro. La tabla `movimientos_saldo` solo la llena el trigger desde que se instala; para lo anterior se arma aquí un
historial a partir de lo único que hay:
  - una fila al crear la cuenta (con el capital),
  - una fila por cada ejecución (con lo que movió, igual que Operar: compra resta monto+comisión; venta suma monto−comisión),
  - UNA fila «ajuste estimado» con lo que ninguna operación explica (saldo de hoy − capital − operaciones), porque no se
    sabe cuándo se puso o quitó ese dinero. Se fecha así:
      · sobra dinero y alguna operación lo necesitó -> un segundo antes de la primera operación que habría dejado el
        saldo en negativo (como muy tarde, el dinero ya estaba ahí);
      · sobra dinero y nadie lo necesitó -> al crear la cuenta;
      · falta dinero -> en el momento de sembrar.
La última fila siempre deja el saldo de hoy.
"""
from datetime import datetime, timedelta
from decimal import Decimal
from typing import List, Sequence

from simultradia.domain.entities.cuenta_simulada_entity import CuentaSimulada
from simultradia.domain.entities.movimiento_saldo_entity import ORIGEN_AJUSTE, ORIGEN_HISTORIAL, MovimientoSaldo
from simultradia.domain.entities.orden_entity import Ejecucion
from simultradia.domain.reglas.reconstruccion import TOLERANCIA_DINERO, flujo_de

_UN_SEGUNDO = timedelta(seconds=1)


def armar_historial(cuenta: CuentaSimulada, ejecuciones: Sequence[Ejecucion], ahora: datetime) -> List[MovimientoSaldo]:
    """Las filas de auditoría del pasado de una cuenta, en orden y con su cadena de saldos ya calculada."""
    ordenadas = sorted(ejecuciones, key=lambda e: (e.ejecutada_en, e.id_ejecucion or 0))
    capital = cuenta.capital_inicial
    creada = cuenta.creada_en or (ordenadas[0].ejecutada_en - _UN_SEGUNDO if ordenadas else ahora)
    flujos = [flujo_de(e) for e in ordenadas]
    sobrante = cuenta.saldo_disponible - (capital + sum(flujos, Decimal(0)))

    cambios = [(creada, 0, None), *[(e.ejecutada_en, 2, f) for e, f in zip(ordenadas, flujos)]]    # (momento, orden, diferencia)
    if abs(sobrante) > TOLERANCIA_DINERO:
        if sobrante < 0:
            momento = ahora
        else:
            momento, saldo = creada, capital
            for e, f in zip(ordenadas, flujos):
                if saldo + f < 0:
                    momento = max(e.ejecutada_en - _UN_SEGUNDO, creada)
                    break
                saldo += f
        cambios.append((momento, 1, sobrante))

    movimientos: List[MovimientoSaldo] = []
    saldo = None
    for momento, orden, diferencia in sorted(cambios, key=lambda c: (c[0], c[1])):
        if diferencia is None:
            movimientos.append(MovimientoSaldo(cuenta.id_cuenta, momento, capital, capital, ORIGEN_HISTORIAL))
            saldo = capital
        else:
            movimientos.append(MovimientoSaldo(
                cuenta.id_cuenta, momento, saldo + diferencia, capital, ORIGEN_AJUSTE if orden == 1 else ORIGEN_HISTORIAL,
                saldo_antes=saldo, capital_antes=capital))
            saldo += diferencia
    return movimientos
