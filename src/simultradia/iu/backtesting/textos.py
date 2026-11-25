"""Textos y reglas de presentación de Backtesting. Python puro (sin tkinter): se prueba solo.

Todo lo que ve el usuario sale de aquí, así las pestañas lo escriben igual. Aquí también se pasa de las reglas
guardadas al texto de los campos del formulario (`reglas_a_texto`) y se redacta, en lenguaje simple, qué hace una
estrategia y cómo le fue.
"""
from decimal import Decimal
from typing import Optional, Tuple

from simultradia.domain.entities.backtest_entity import ResultadoBacktest
from simultradia.domain.enums import MotivoSalida
from simultradia.domain.reglas.estrategia import OPERADORES, SERIES, ReglasEstrategia
from simultradia.iu.formato import dinero, porcentaje
from simultradia.services.backtesting_service import SolicitudCondicion, SolicitudReglas

POCAS_OPERACIONES = 10     # con menos operaciones que esto, el resultado puede ser pura suerte
_MOTIVO = {MotivoSalida.SENAL: "Señal", MotivoSalida.STOP_LOSS: "Stop-loss",
           MotivoSalida.TAKE_PROFIT: "Take-profit", MotivoSalida.FIN_DEL_PERIODO: "Fin del periodo"}


def numero(valor) -> str:
    """30.0 -> «30»; 70.5 -> «70,5»; Decimal('0.10') -> «0,1»."""
    return "{:f}".format(Decimal(str(valor)).normalize()).replace(".", ",")


def fecha(dia) -> str:
    return dia.strftime("%d/%m/%Y")


def motivo(m: MotivoSalida) -> str:
    return _MOTIVO[m]


# ---------------------------------------------------------------------------- reglas <-> texto
def reglas_a_texto(r: ReglasEstrategia) -> SolicitudReglas:
    """Las reglas tal como se escriben en el formulario (con coma decimal y los nombres de los indicadores)."""
    def condiciones(grupo):
        return tuple(SolicitudCondicion(c.izquierda, c.operador,
                                        SERIES[c.derecha].texto if isinstance(c.derecha, str) else numero(c.derecha))
                     for c in grupo.condiciones)

    return SolicitudReglas(
        modo_entrada=r.entrada.modo, entrada=condiciones(r.entrada),
        modo_salida=r.salida.modo, salida=condiciones(r.salida),
        stop_loss="" if r.stop_loss_pct is None else numero(r.stop_loss_pct),
        take_profit="" if r.take_profit_pct is None else numero(r.take_profit_pct),
        tamano=numero(r.tamano_pct))


def _unir(modo: str, condiciones: Tuple[SolicitudCondicion, ...]) -> str:
    frases = ["%s %s %s" % (SERIES[c.izquierda].texto if c.izquierda in SERIES else "…",
                            OPERADORES.get(c.operador, "…"), c.derecha.strip() or "…") for c in condiciones]
    return (" y ".join(frases)) if modo == "todas" else (" o ".join(frases))


def describir_estrategia(ticker: Optional[str], sr: SolicitudReglas) -> str:
    """«Qué hará esta estrategia», en lenguaje simple, a partir de lo escrito en el formulario."""
    activo = " %s" % ticker if ticker else ""
    if sr.entrada:
        compra = "Compra%s cuando %s." % (activo, _unir(sr.modo_entrada, sr.entrada))
    else:
        compra = "Todavía no definiste cuándo comprar."
    salidas = []
    if sr.salida:
        salidas.append("cuando %s" % _unir(sr.modo_salida, sr.salida))
    if sr.stop_loss.strip():
        salidas.append("si cae %s %% desde la entrada" % sr.stop_loss.strip())
    if sr.take_profit.strip():
        salidas.append("si sube %s %% desde la entrada" % sr.take_profit.strip())
    venta = ("Vende %s." % ", o ".join(salidas)) if salidas else "No vende: mantiene hasta el final del periodo."
    return "%s %s Invierte el %s %% del capital en cada compra. La señal se mira al cierre de la vela y la orden se " \
           "ejecuta en la apertura de la siguiente." % (compra, venta, sr.tamano.strip() or "…")


def describir_reglas(r: ReglasEstrategia, ticker: Optional[str] = None) -> str:
    return describir_estrategia(ticker, reglas_a_texto(r))


# ---------------------------------------------------------------------------- resultados
def nombre_sugerido(r: ResultadoBacktest) -> str:
    return ("%s · %s – %s" % (r.ticker, fecha(r.desde), fecha(r.hasta)))[:100]


def encabezado(r: ResultadoBacktest) -> str:
    return "%s · %s · velas de 1 día · %s – %s" % (r.ticker, r.nombre_activo, fecha(r.desde), fecha(r.hasta))


def veredicto(r: ResultadoBacktest) -> Tuple[str, str, str]:
    """(título, tono, explicación). El tono es «bien», «mal» o «aviso»: la pantalla lo pasa a color."""
    if not r.operaciones:
        return ("No hizo ninguna operación", "aviso",
                "Las condiciones de compra nunca se cumplieron en este periodo. Prueba con otras condiciones o con "
                "un periodo más largo.")
    gano = r.rentabilidad_pct > r.buy_hold_pct
    empato = r.rentabilidad_pct == r.buy_hold_pct
    detalle = "Tu estrategia %s %s y comprar y mantener %s %s." % (
        "ganó" if r.rentabilidad_pct >= 0 else "perdió", porcentaje(abs(r.rentabilidad_pct)),
        "ganó" if r.buy_hold_pct >= 0 else "perdió", porcentaje(abs(r.buy_hold_pct)))
    detalle += " Estuvo invertida el %s %% del tiempo y su peor caída fue %s contra %s." % (
        numero(round(r.tiempo_invertido_pct)), porcentaje(Decimal(str(round(r.caida_maxima, 1)))),
        porcentaje(Decimal(str(round(r.caida_maxima_buy_hold, 1)))))
    if len(r.operaciones) < POCAS_OPERACIONES:
        detalle += (" Con solo %d %s el resultado no es confiable: puede ser suerte." % (
            len(r.operaciones), "operación" if len(r.operaciones) == 1 else "operaciones"))
    if empato:
        return "Dio lo mismo que comprar y mantener.", "aviso", detalle
    return ("Le ganó a comprar y mantener." if gano else "Perdió contra comprar y mantener.",
            "bien" if gano else "mal", detalle)


def moneda_dinero(valor: Decimal, r: ResultadoBacktest, con_signo: bool = False) -> str:
    return dinero(valor, r.moneda, con_signo)


# ---------------------------------------------------------------------------- tabla de estrategias guardadas
def texto_compra(r: ReglasEstrategia) -> str:
    sr = reglas_a_texto(r)
    return _unir(sr.modo_entrada, sr.entrada) or "—"


def texto_venta(r: ReglasEstrategia) -> str:
    sr = reglas_a_texto(r)
    partes = [_unir(sr.modo_salida, sr.salida)] if sr.salida else []
    if sr.stop_loss:
        partes.append("cae %s %%" % sr.stop_loss)
    if sr.take_profit:
        partes.append("sube %s %%" % sr.take_profit)
    return " o ".join(partes) or "—"
