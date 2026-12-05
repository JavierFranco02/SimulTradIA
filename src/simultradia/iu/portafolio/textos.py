"""Reglas de presentación de Portafolio. Python puro (sin tkinter): se prueba solo.

Aquí se filtra y se resume la lista de operaciones cerradas, se agrupa la distribución del patrimonio para que no
sature la vista y se escriben los textos cortos (motivo, racha). La pantalla solo dibuja lo que sale de aquí.
"""
from datetime import date
from decimal import Decimal
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

from simultradia.domain.reglas.portafolio import exposicion_pct

RESULTADOS = (("todas", "Todas"), ("ganadoras", "Ganadoras"), ("perdedoras", "Perdedoras"))
_MOTIVOS: Dict[str, str] = {"mercado": "Manual", "limite": "Límite", "stop_loss": "Stop-loss",
                            "take_profit": "Take-profit"}


def motivo(clave: Optional[str]) -> str:
    """Cómo se cerró una operación. Las anteriores a que se guardara el dato no lo tienen: «—»."""
    return _MOTIVOS.get(clave or "", "—")


def racha(valor: int) -> str:
    """+3 -> «3 ganadoras seguidas»; -1 -> «1 perdedora seguida»; 0 -> «—»."""
    if valor == 0:
        return "—"
    n = abs(valor)
    if valor > 0:
        return "%d %s" % (n, "ganadora" if n == 1 else "ganadoras")
    return "%d %s" % (n, "perdedora" if n == 1 else "perdedoras")


# ---------------------------------------------------------------------------- operaciones cerradas
def filtrar_operaciones(items: Sequence, ticker: Optional[str], resultado: str,
                        desde: Optional[date], hasta: Optional[date]) -> List:
    """`items` son OperacionResultado (con `.operacion`). Cada filtro vacío (None / «todas») no filtra. Los días son
    los de la hora local, que es la que se ve en la tabla; `desde` y `hasta` van incluidos."""
    salida = []
    for item in items:
        o = item.operacion
        if ticker and o.ticker != ticker:
            continue
        if resultado == "ganadoras" and o.ganancia_realizada <= 0:
            continue
        if resultado == "perdedoras" and o.ganancia_realizada >= 0:
            continue
        dia = o.cerrada_en.astimezone().date()
        if (desde is not None and dia < desde) or (hasta is not None and dia > hasta):
            continue
        salida.append(item)
    return salida


class Totales(NamedTuple):
    cantidad: int
    ganancia: Decimal
    mejor: Optional[Decimal]
    peor: Optional[Decimal]
    duracion_media: Optional[float]        # segundos; None si ninguna tiene fecha de apertura
    comisiones: Decimal


def totales(items: Sequence) -> Totales:
    """Las cifras de la franja de «Operaciones cerradas», de lo que dejaron pasar los filtros."""
    operaciones = [i.operacion for i in items]
    ganancias = [o.ganancia_realizada for o in operaciones]
    duraciones = [(o.cerrada_en - o.abierta_en).total_seconds() for o in operaciones if o.abierta_en is not None]
    return Totales(len(operaciones), sum(ganancias, Decimal(0)), max(ganancias, default=None),
                   min(ganancias, default=None),
                   sum(duraciones) / len(duraciones) if duraciones else None,
                   sum((o.comisiones for o in operaciones), Decimal(0)))


# ---------------------------------------------------------------------------- por activo
def mejor_y_peor(filas: Sequence) -> Tuple[Optional[object], Optional[object]]:
    """(mejor, peor) por ganancia total (realizada + no realizada). Con un solo activo no hay «peor»."""
    if not filas:
        return None, None
    ordenadas = sorted(filas, key=lambda f: f.pnl_total)
    return ordenadas[-1], (ordenadas[0] if len(ordenadas) > 1 else None)


# ---------------------------------------------------------------------------- distribución
class TramoDistribucion(NamedTuple):
    texto: str
    valor: Decimal
    porcentaje: Decimal
    es_otros: bool


def agrupar_distribucion(saldo: Decimal, posiciones: Sequence, patrimonio: Decimal,
                         visibles: int) -> List[TramoDistribucion]:
    """El saldo y, uno por uno, los `visibles` activos de más valor; todo lo demás se junta en «Otros (n)». Así la
    barra y la lista no crecen aunque haya muchos activos. `posiciones` ya trae `ticker` y `valor`."""
    if patrimonio <= 0:
        return []
    tramos = [TramoDistribucion("Saldo disponible", saldo, exposicion_pct(saldo, patrimonio), False)]
    ordenadas = sorted(posiciones, key=lambda p: -p.valor)
    for p in ordenadas[:visibles]:
        tramos.append(TramoDistribucion(p.ticker, p.valor, exposicion_pct(p.valor, patrimonio), False))
    resto = ordenadas[visibles:]
    if resto:
        valor = sum((p.valor for p in resto), Decimal(0))
        tramos.append(TramoDistribucion("Otros (%d)" % len(resto), valor, exposicion_pct(valor, patrimonio), True))
    return tramos
