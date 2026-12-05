"""Gráficos de Inicio, dibujados en una Figure de matplotlib (sin tkinter: se prueba solo).

  - dibujar_patrimonio_24h: solo la línea del patrimonio de las últimas 24 h, sin panel de caída ni selector de rango.
    Lo que sube respecto de hace 24 h se rellena en verde y lo que baja, en rojo. Si faltan datos (el worker estuvo
    apagado) el tramo se dibuja punteado: así no parece que el patrimonio cambió en línea recta.
  - dibujar_reparto: el anillo con cómo se reparte el dinero entre saldo y tipos de activo.
"""
from datetime import timedelta
from decimal import Decimal
from typing import List, Optional, Sequence

from matplotlib.ticker import FuncFormatter, MaxNLocator

from simultradia.domain.entities.resumen_inicio_entity import GrupoReparto
from simultradia.domain.entities.snapshot_entity import SnapshotPortafolio
from simultradia.iu.components.candle_render import _estilizar        # helper compartido con los demás gráficos
from simultradia.iu.components.equity_render import etiquetas_eje_x, marcas_eje_x
from simultradia.iu.formato import dinero, unidades
from simultradia.iu.styles import Palette

HORAS = 24
_HUECO_SEGUNDOS = 600          # entre dos fotos seguidas (una por minuto) más que esto = faltan datos
_COLORES_TIPO = (Palette.EMA, Palette.SMA, Palette.BOLLINGER, Palette.RSI, Palette.ALZA, Palette.CALMA)


def _vacio(figura, texto: str) -> None:
    figura.text(0.5, 0.5, texto, ha="center", va="center", color=Palette.TEXTO, fontsize=Palette.TAMANO_TEXTO + 2)


def _numero_eje(valor: float, _posicion) -> str:
    return unidades(Decimal(str(round(valor, 2))))


def dibujar_patrimonio_24h(figura, puntos: Optional[Sequence[SnapshotPortafolio]],
                           referencia: Optional[float] = None) -> None:
    """`puntos` es la curva entera; se dibujan los de las últimas 24 h. `referencia` es el patrimonio de hace 24 h
    (línea punteada); si falta, el primer punto visible."""
    figura.clear()
    figura.set_facecolor(Palette.FONDO)
    vistos = [] if not puntos else [p for p in puntos if p.momento >= puntos[-1].momento - timedelta(hours=HORAS)]
    if len(vistos) < 2:
        _vacio(figura, "Tu curva aparecerá en unos minutos.\nDeja correr el worker.")
        return
    xs = [p.momento.timestamp() for p in vistos]
    ys = [float(p.patrimonio_total) for p in vistos]
    base = ys[0] if referencia is None else referencia
    color = Palette.ALZA if ys[-1] >= base else Palette.BAJA

    ejes = figura.add_subplot(1, 1, 1)
    figura.subplots_adjust(left=0.02, right=0.88, top=0.95, bottom=0.2)
    _estilizar(ejes)
    ejes.fill_between(xs, base, [max(y, base) for y in ys], color=Palette.ALZA, alpha=0.18, linewidth=0)
    ejes.fill_between(xs, base, [min(y, base) for y in ys], color=Palette.BAJA, alpha=0.18, linewidth=0)
    ejes.axhline(base, color=Palette.TEXTO, linestyle="--", linewidth=0.8, alpha=0.8)

    tramos, inicio = [], 0                                   # tramos continuos; entre ellos faltan datos
    for i in range(1, len(xs)):
        if xs[i] - xs[i - 1] > _HUECO_SEGUNDOS:
            tramos.append((inicio, i))
            inicio = i
    tramos.append((inicio, len(xs)))
    for desde, hasta in tramos:
        ejes.plot(xs[desde:hasta], ys[desde:hasta], color=color, linewidth=1.8)
    for (_a, fin), _siguiente in zip(tramos, tramos[1:]):
        ejes.plot([xs[fin - 1], xs[fin]], [ys[fin - 1], ys[fin]], color=Palette.TEXTO, linestyle=":", linewidth=1.2)

    minimo, maximo = min(ys + [base]), max(ys + [base])
    holgura = (maximo - minimo) * 0.1 or max(abs(maximo) * 0.005, 1.0)
    ejes.set_ylim(minimo - holgura, maximo + holgura)
    ejes.set_xlim(xs[0], xs[-1])
    ejes.yaxis.set_major_locator(MaxNLocator(nbins=4))
    ejes.yaxis.set_major_formatter(FuncFormatter(_numero_eje))
    ejes.annotate(dinero(Decimal(str(round(ys[-1], 2))), "").strip(), xy=(1, ys[-1]),
                  xycoords=("axes fraction", "data"), xytext=(3, 0), textcoords="offset points", va="center",
                  fontsize=Palette.TAMANO_TEXTO, color=Palette.FONDO, annotation_clip=False,
                  bbox=dict(boxstyle="square,pad=0.25", fc=color, ec="none"))
    marcas = marcas_eje_x(vistos[0].momento, vistos[-1].momento)
    ejes.set_xticks([m.timestamp() for m in marcas])
    ejes.set_xticklabels(etiquetas_eje_x(marcas))


def colores_reparto(grupos: Sequence[GrupoReparto]) -> List[str]:
    """El color de cada grupo (el mismo en el anillo y en la lista): el saldo en gris, los tipos de activo en color."""
    colores = iter(_COLORES_TIPO)
    return [Palette.TEXTO if g.tipo is None else next(colores, Palette.GRILLA) for g in grupos]


def dibujar_reparto(figura, grupos: Sequence[GrupoReparto], centro: str = "", subtitulo: str = "") -> None:
    """Un anillo con una porción por grupo y, en el centro, una cifra (por ejemplo «54 %») con su rótulo."""
    figura.clear()
    figura.set_facecolor(Palette.FONDO)
    valores = [float(g.valor) for g in grupos]
    if not grupos or sum(valores) <= 0:
        _vacio(figura, "Sin datos")
        return
    ejes = figura.add_axes([0.03, 0.03, 0.94, 0.94])
    ejes.set_facecolor(Palette.FONDO)
    ejes.pie(valores, colors=colores_reparto(grupos), startangle=90, counterclock=False,
             wedgeprops=dict(width=0.3, edgecolor=Palette.FONDO, linewidth=2))
    ejes.set_aspect("equal")
    if centro:
        ejes.text(0, 0.08, centro, ha="center", va="center", color="white", fontsize=Palette.TAMANO_TEXTO + 8,
                  fontweight="bold")
        ejes.text(0, -0.2, subtitulo, ha="center", va="center", color=Palette.TEXTO, fontsize=Palette.TAMANO_TEXTO)
