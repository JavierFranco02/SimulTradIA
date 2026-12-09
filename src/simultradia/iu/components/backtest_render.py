"""Dibuja el resultado de un backtesting en una Figure de matplotlib: capital (o precio con las señales) y, debajo,
la caída desde el máximo de la estrategia.

No usa tkinter: recibe la figura y los datos y los dibuja. Así se puede probar sin ventana.
BacktestChart (el componente) solo pone esta figura dentro de la interfaz.

Dos modos para el panel de arriba:
  - "capital": el capital de la estrategia (verde si terminó sobre el capital inicial, roja si no) contra comprar y
    mantener (gris punteado). Escala ajustada a lo que se ve; el capital inicial solo se marca si cabe en ella.
  - "precio": el precio con ▲ en cada compra y ▼ en cada venta.
Eje horizontal: las etiquetas salen SOLO bajo el panel de abajo (el de arriba conserva las marcas y la grilla). Una
marca cada tantas velas, con el día y el mes (y el año al empezar y al cambiar). Las fechas son las del día UTC de
cada vela diaria, que es el día de mercado.
"""
from decimal import Decimal
from typing import Dict, List, NamedTuple, Optional, Sequence

from matplotlib.ticker import FuncFormatter, MaxNLocator

from simultradia.analisis.metricas import caidas
from simultradia.domain.entities.backtest_entity import PuntoBacktest, ResultadoBacktest
from simultradia.iu.components.candle_render import _estilizar, _rotular, indices_eje_x
from simultradia.iu.formato import dinero, porcentaje, precio, unidades
from simultradia.iu.styles import Palette

MODOS = ("capital", "precio")
_ALTURA = (6, 2.4)      # altura relativa del panel de arriba y del de caída (como la curva de Portafolio)
_MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


class Dibujo(NamedTuple):
    ejes: object                      # los ejes de arriba (para saber si el mouse está encima)
    puntos: List[PuntoBacktest]
    texto: object                     # la línea de datos de arriba a la izquierda
    modo: str


def _cifra(valor: Decimal) -> str:
    return dinero(valor, "").strip()


def texto_de_punto(p: PuntoBacktest, modo: str = "capital") -> str:
    """Una línea con el día de la vela y sus datos."""
    dia = p.momento.strftime("%d/%m/%Y")
    if modo == "precio":
        return "%s   Precio %s" % (dia, precio(p.cierre))
    return "%s   Estrategia %s   Comprar y mantener %s" % (dia, _cifra(p.capital), _cifra(p.buy_hold))


def etiquetas_eje_x(puntos: Sequence[PuntoBacktest], indices: Sequence[int]) -> List[str]:
    """«19 oct» y, en la primera marca o al cambiar el año, debajo el año."""
    etiquetas, anterior = [], None
    for i in indices:
        m = puntos[i].momento
        texto = "%d %s" % (m.day, _MESES[m.month - 1])
        if anterior is None or m.year != anterior:
            texto += "\n%d" % m.year
        etiquetas.append(texto)
        anterior = m.year
    return etiquetas


def _numero_eje(valor: float, _posicion) -> str:
    return unidades(Decimal(str(round(valor, 2))))


def _porcentaje_eje(valor: float, _posicion) -> str:
    return porcentaje(Decimal(str(round(0.0 if abs(valor) < 1e-9 else valor, 2))))


def _extremos(r: ResultadoBacktest) -> Dict[int, tuple]:
    """Posición (en velas) de cada operación: {n: (entrada, salida)}. Falta si la vela no está en el gráfico."""
    indice = {p.momento: i for i, p in enumerate(r.puntos)}
    return {n: (indice.get(o.operacion.abierta_en), indice.get(o.operacion.cerrada_en))
            for n, o in enumerate(r.operaciones)}


def dibujar_backtest(figura, r: Optional[ResultadoBacktest], modo: str = "capital",
                     resaltar: Optional[int] = None) -> Optional[Dibujo]:
    """Redibuja todo. `resaltar` es el número (desde 0) de una operación a marcar con una franja."""
    figura.clear()
    figura.set_facecolor(Palette.FONDO)
    if r is None or len(r.puntos) < 2:
        figura.text(0.5, 0.5, "Ejecuta una prueba para ver su resultado.", ha="center", va="center",
                    color=Palette.TEXTO, fontsize=Palette.TAMANO_TEXTO + 2)
        return None

    puntos = r.puntos
    xs = list(range(len(puntos)))
    capital = [float(p.capital) for p in puntos]
    base = float(r.capital_inicial)
    color = Palette.ALZA if capital[-1] >= base else Palette.BAJA
    cuadricula = figura.add_gridspec(2, 1, height_ratios=list(_ALTURA), hspace=0.08,
                                     left=0.03, right=0.92, top=0.98, bottom=0.14)
    arriba = figura.add_subplot(cuadricula[0, 0])
    abajo = figura.add_subplot(cuadricula[1, 0], sharex=arriba)
    for ejes in (arriba, abajo):
        _estilizar(ejes)
    arriba.tick_params(labelbottom=False)      # las fechas van solo bajo el panel de abajo

    if modo == "precio":
        cierres = [float(p.cierre) for p in puntos]
        arriba.plot(xs, cierres, color=Palette.TEXTO, linewidth=1.2)
        entradas, salidas = [], []
        for o, (i_entrada, i_salida) in zip(r.operaciones, _extremos(r).values()):
            if i_entrada is not None:
                entradas.append((i_entrada, float(o.operacion.precio_entrada)))
            if i_salida is not None:
                salidas.append((i_salida, float(o.operacion.precio_salida)))
        if entradas:
            arriba.scatter(*zip(*entradas), marker="^", s=42, color=Palette.ALZA, zorder=3, label="Compra")
        if salidas:
            arriba.scatter(*zip(*salidas), marker="v", s=42, color=Palette.BAJA, zorder=3, label="Venta")
        arriba.margins(x=0.01, y=0.1)
        etiqueta = precio(puntos[-1].cierre)
        y_final, color_etiqueta = cierres[-1], Palette.TEXTO
    else:
        buy_hold = [float(p.buy_hold) for p in puntos]
        arriba.plot(xs, buy_hold, color=Palette.TEXTO, linestyle="--", linewidth=1, label="Comprar y mantener")
        arriba.plot(xs, capital, color=color, linewidth=1.5, label="Tu estrategia")
        minimo, maximo = min(capital + buy_hold), max(capital + buy_hold)
        holgura = (maximo - minimo) * 0.08 or max(abs(maximo) * 0.005, 1.0)
        arriba.set_ylim(minimo - holgura, maximo + holgura)
        if minimo - holgura <= base <= maximo + holgura:       # solo si cabe: si no, aplastaría las curvas
            arriba.axhline(base, color=Palette.TEXTO, linestyle=":", linewidth=0.8, alpha=0.8)
        etiqueta = _cifra(puntos[-1].capital)
        y_final, color_etiqueta = capital[-1], color
    arriba.annotate(etiqueta, xy=(1, y_final), xycoords=("axes fraction", "data"), xytext=(3, 0),
                    textcoords="offset points", va="center", fontsize=Palette.TAMANO_TEXTO, color=Palette.FONDO,
                    annotation_clip=False, bbox=dict(boxstyle="square,pad=0.25", fc=color_etiqueta, ec="none"))
    arriba.set_xlim(-1, len(puntos))
    arriba.yaxis.set_major_locator(MaxNLocator(nbins=6))
    if modo != "precio":
        arriba.yaxis.set_major_formatter(FuncFormatter(_numero_eje))
    if arriba.get_legend_handles_labels()[0]:
        arriba.legend(loc="upper left", bbox_to_anchor=(0.0, 0.93), ncol=3, frameon=False,
                      labelcolor=Palette.TEXTO, fontsize=Palette.TAMANO_TEXTO)
    texto = arriba.text(0.01, 0.97, texto_de_punto(puntos[-1], modo), transform=arriba.transAxes,
                        va="top", ha="left", color=Palette.TEXTO, fontsize=Palette.TAMANO_TEXTO)

    bajadas = caidas(capital)
    abajo.fill_between(xs, bajadas, 0, color=Palette.BAJA, alpha=0.55, linewidth=0)
    abajo.set_ylim(min(min(bajadas) * 1.2, -1.0), 0)
    abajo.yaxis.set_major_locator(MaxNLocator(nbins=3))
    abajo.yaxis.set_major_formatter(FuncFormatter(_porcentaje_eje))
    _rotular(abajo, "Caída desde el máximo (estrategia)")

    if resaltar is not None and 0 <= resaltar < len(r.operaciones):
        i_entrada, i_salida = _extremos(r)[resaltar]
        if i_entrada is not None and i_salida is not None:
            for ejes in (arriba, abajo):
                ejes.axvspan(i_entrada - 0.5, i_salida + 0.5, color=Palette.EMA, alpha=0.25, linewidth=0)

    marcas = indices_eje_x(len(puntos))
    abajo.set_xticks(marcas)
    abajo.set_xticklabels(etiquetas_eje_x(puntos, marcas))
    return Dibujo(arriba, puntos, texto, modo)
