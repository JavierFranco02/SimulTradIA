"""Reglas puras de Replay: qué rango se puede repasar y qué toca una vela durante el repaso.

Python puro (sin BD, sin tkinter, sin red). El servicio de Replay las usa vela a vela:

  - Una orden LÍMITE pendiente se ejecuta cuando la vela llega a su precio (con el mínimo en una compra, con el
    máximo en una venta). Si la vela abre ya más allá del límite (un hueco), se ejecuta a la apertura, que es
    mejor para quien opera.
  - El STOP-LOSS y el TAKE-PROFIT de una posición se miran igual. Si una misma vela toca los dos no se puede saber
    cuál fue primero: se toma el stop-loss (el caso malo), para no regalar ganancias que quizá no existieron.
  - Lo que se manda DURANTE una vela empieza a evaluarse en la siguiente.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, List, Optional, Sequence, Tuple, TypeVar

from simultradia.domain.entities.vela_entity import Vela
from simultradia.domain.enums import IntervaloVela, LadoOrden, TipoOrden
from simultradia.domain.reglas.intervalos import SEGUNDOS

PUNTOS_CURVA_GUARDADOS = 300   # puntos de la curva de capital que se conservan al terminar (la curva entera tiene uno por vela)
TOPE_VELAS = 7777        # velas como máximo en una sesión (de 15 min: ~81 días; de 1 h: ~324; diarias: ~21 años)
VELAS_PREVIAS = 100      # velas anteriores al inicio que se descargan para que los indicadores ya vengan "calientes"
INTERVALOS: Tuple[IntervaloVela, ...] = (IntervaloVela.M15, IntervaloVela.H1, IntervaloVela.D1)

# Cuánto historial entrega cada fuente de las velas pequeñas: (nombre de la fuente, intervalo) -> días hacia atrás.
# Yahoo solo da los últimos días de las velas de 15 min y 1 h; Binance, todo.
_DIAS_DE_HISTORIAL: Dict[Tuple[str, IntervaloVela], int] = {
    ("Yahoo Finance", IntervaloVela.M15): 59,
    ("Yahoo Finance", IntervaloVela.H1): 729,
}


def inicio_del_dia(dia: date) -> datetime:
    return datetime(dia.year, dia.month, dia.day, tzinfo=timezone.utc)


def primer_dia_disponible(fuente: str, intervalo: IntervaloVela, ahora: datetime) -> Optional[date]:
    """El día más antiguo que la fuente entrega para ese intervalo (con las velas previas incluidas).
    None si la fuente no limita el historial."""
    dias = _DIAS_DE_HISTORIAL.get((fuente, intervalo))
    if dias is None:
        return None
    previas = timedelta(seconds=SEGUNDOS[intervalo] * VELAS_PREVIAS)
    return (ahora - timedelta(days=dias) + previas).date() + timedelta(days=1)


def velas_estimadas(inicio: datetime, fin: datetime, intervalo: IntervaloVela) -> int:
    """Cuántas velas caben en [inicio, fin) si el mercado no cierra nunca (como la cripto). Es un máximo."""
    return int((fin - inicio).total_seconds() // SEGUNDOS[intervalo])


def validar_rango(inicio: Optional[date], fin: Optional[date], intervalo: Optional[IntervaloVela],
                  fuente: str, cripto: bool, ahora: datetime) -> Dict[str, str]:
    """Los errores (campo -> mensaje) del rango pedido. Vacío si se puede."""
    errores: Dict[str, str] = {}
    hoy = ahora.astimezone(timezone.utc).date()
    if intervalo not in INTERVALOS:
        errores["intervalo"] = "Elige el intervalo de las velas."
    if inicio is None:
        errores["fecha_inicio"] = "Elige la fecha de inicio."
    if fin is None:
        errores["fecha_fin"] = "Elige la fecha final."
    if errores:
        return errores
    if fin >= hoy:
        errores["fecha_fin"] = "La fecha final debe ser anterior a hoy: el replay es con días ya cerrados."
    elif inicio > fin:
        errores["fecha_inicio"] = "La fecha de inicio no puede ser posterior a la final."
    if "fecha_inicio" not in errores:
        primero = primer_dia_disponible(fuente, intervalo, ahora)
        if primero is not None and inicio < primero:
            errores["fecha_inicio"] = ("%s solo entrega velas de %s desde el %s. Elige esa fecha o una posterior."
                                       % (fuente, intervalo.value, primero.strftime("%d/%m/%Y")))
    if not errores and cripto:
        cantidad = velas_estimadas(inicio_del_dia(inicio), inicio_del_dia(fin) + timedelta(days=1), intervalo)
        if cantidad > TOPE_VELAS:
            errores["fecha_fin"] = ("Ese rango tiene unas %d velas y el máximo es %d. Acórtalo o usa un "
                                    "intervalo más grande." % (cantidad, TOPE_VELAS))
    return errores


def limite_en_vela(lado: LadoOrden, limite: Decimal, vela: Vela) -> Optional[Decimal]:
    """El precio al que se ejecuta una orden límite en esta vela, o None si la vela no llegó al límite."""
    if lado == LadoOrden.COMPRA:
        return min(limite, vela.apertura) if vela.minimo <= limite else None
    return max(limite, vela.apertura) if vela.maximo >= limite else None


def proteccion_en_vela(stop_loss: Optional[Decimal], take_profit: Optional[Decimal],
                       vela: Vela) -> Optional[Tuple[TipoOrden, Decimal]]:
    """(tipo, precio de salida) si la vela tocó el stop-loss o el take-profit de una posición; si no, None.
    Con un hueco (la vela abre más allá del nivel) se sale a la apertura. Si toca los dos, gana el stop-loss."""
    if stop_loss is not None and vela.minimo <= stop_loss:
        return TipoOrden.STOP_LOSS, min(stop_loss, vela.apertura)
    if take_profit is not None and vela.maximo >= take_profit:
        return TipoOrden.TAKE_PROFIT, max(take_profit, vela.apertura)
    return None


@dataclass(frozen=True)
class ResumenPeriodo:
    """Lo que se vería en la cabecera del activo en ese momento del replay (como en Operar, pero con velas pasadas)."""
    maximo: Decimal
    minimo: Decimal
    volumen: Optional[Decimal]      # en dinero (volumen x cierre de cada vela); None si el activo no informa volumen
    cambio_pct: Optional[Decimal]   # número legible (1,5 = 1,5 %) desde el cierre anterior al período
    periodo: str                    # "24 h" en cripto, "del día" en el resto


def resumen_del_periodo(velas: Sequence[Vela], intervalo: IntervaloVela, cripto: bool) -> Optional[ResumenPeriodo]:
    """Máximo, mínimo, volumen y cambio del período de la ÚLTIMA vela revelada: las últimas 24 h en cripto (no cierra
    nunca) y el día UTC de esa vela en lo demás. Solo mira las velas recibidas, que ya son pasado."""
    if not velas:
        return None
    ultima = velas[-1]
    if cripto:
        corte = ultima.momento + timedelta(seconds=SEGUNDOS[intervalo]) - timedelta(hours=24)
        del_periodo = [v for v in velas if v.momento >= corte]
    else:
        dia = ultima.momento.astimezone(timezone.utc).date()
        del_periodo = [v for v in velas if v.momento.astimezone(timezone.utc).date() == dia]
    anteriores = velas[:len(velas) - len(del_periodo)]
    referencia = anteriores[-1].cierre if anteriores else del_periodo[0].apertura
    cambio = ((ultima.cierre - referencia) / referencia * 100) if referencia > 0 else None
    volumen = sum((v.volumen * v.cierre for v in del_periodo), Decimal(0))
    return ResumenPeriodo(maximo=max(v.maximo for v in del_periodo), minimo=min(v.minimo for v in del_periodo),
                          volumen=volumen if volumen > 0 else None, cambio_pct=cambio,
                          periodo="24 h" if cripto else "del día")


T = TypeVar("T")


def reducir_curva(puntos: Sequence[T], maximo: int = PUNTOS_CURVA_GUARDADOS) -> List[T]:
    """Deja como mucho `maximo` puntos repartidos parejo, siempre con el primero y el último. Con menos puntos que
    el máximo no toca nada. Sirve para guardar la curva de una sesión larga sin conservar un punto por vela."""
    n = len(puntos)
    if maximo < 2 or n <= maximo:
        return list(puntos)
    indices = sorted({round(i * (n - 1) / (maximo - 1)) for i in range(maximo)})
    return [puntos[i] for i in indices]
