"""Dibuja la LÍNEA del patrimonio contra una referencia en unos ejes de matplotlib (sin tkinter: se prueba solo).

La comparten Inicio (gráfico compacto de 24 h), Portafolio y Replay (a través de `equity_render.dibujar_curva`, que
le suma el panel de caída). Recibe los ejes ya creados y los puntos que se ven; no crea figura ni escribe el eje X.

  - La REFERENCIA es el nivel contra el que se compara: el capital inicial (Portafolio en «Todo», Replay), el patrimonio
    al empezar el periodo (Portafolio en 24 h / 1 sem / 1 mes) o el de hace 24 h (Inicio). Sobre ella se sombrea en
    verde el área de ganancia y en rojo la de pérdida; la línea es verde si termina en o sobre la referencia, roja si no.
  - HUECOS: si entre dos puntos faltan datos (el worker estuvo apagado) esos dos puntos se unen con una línea punteada
    y NO se sombrea el tramo: no se inventan puntos intermedios. Se considera hueco un salto mayor que 10 minutos y que
    5 veces el paso de sus vecinos, así una curva compactada a una foto por hora no sale punteada.
  - ESCALA: se ajusta a lo que se ve (no empieza en 0). `escala_incluye_referencia=True` (Inicio) la estira para que la
    referencia siempre quepa; con False (Portafolio, Replay) la referencia solo se dibuja si cae dentro de la escala,
    para que un capital lejano no aplaste la curva.
"""
from datetime import timedelta
from decimal import Decimal
from typing import List, Optional, Sequence, Tuple

from matplotlib.ticker import FuncFormatter, MaxNLocator

from simultradia.domain.entities.snapshot_entity import SnapshotPortafolio
from simultradia.iu.formato import dinero, unidades
from simultradia.iu.styles import Palette

MINIMO_HUECO_SEGUNDOS = 600     # un salto menor que esto nunca es un hueco
FACTOR_HUECO = 5                # ni uno que sea menos de 5 veces el paso de sus vecinos


def cifra(valor: Decimal) -> str:
    return dinero(valor, "").strip()


def _numero_eje(valor: float, _posicion) -> str:
    return unidades(Decimal(str(round(valor, 2))))


def patrimonio_al_inicio(puntos: Sequence[SnapshotPortafolio], horas: int) -> float:
    """El patrimonio con que empezaba el periodo de las últimas `horas` (contadas desde el último punto): el de la última
    foto en o antes del inicio. Si la curva no llega tan atrás, el de su primer punto. `puntos` no puede estar vacío."""
    corte = puntos[-1].momento - timedelta(hours=horas)
    anteriores = [p for p in puntos if p.momento <= corte]
    return float((anteriores[-1] if anteriores else puntos[0]).patrimonio_total)


def referencia_del_periodo(puntos: Sequence[SnapshotPortafolio], horas: Optional[int],
                           capital_inicial: Decimal) -> float:
    """Contra qué se compara la curva: sin periodo (`horas=None`, «Todo») el capital inicial; con periodo, el patrimonio
    al empezar ese periodo."""
    return float(capital_inicial) if horas is None else patrimonio_al_inicio(puntos, horas)


def tramos_continuos(xs: Sequence[float]) -> List[Tuple[int, int]]:
    """(desde, hasta excluido) de cada tramo sin huecos. Un paso es hueco si supera MINIMO_HUECO_SEGUNDOS y
    FACTOR_HUECO veces el mayor de sus pasos vecinos (el ritmo de ese lugar de la curva)."""
    pasos = [xs[i + 1] - xs[i] for i in range(len(xs) - 1)]
    tramos, inicio = [], 0
    for i, paso in enumerate(pasos):
        normal = max((pasos[j] for j in (i - 1, i + 1) if 0 <= j < len(pasos)), default=paso)
        if paso > max(MINIMO_HUECO_SEGUNDOS, FACTOR_HUECO * normal):
            tramos.append((inicio, i + 1))
            inicio = i + 1
    tramos.append((inicio, len(xs)))
    return tramos


def dibujar_linea_patrimonio(ejes, puntos: Sequence[SnapshotPortafolio], referencia: Optional[float],
                             etiqueta_referencia: Optional[str] = None, escala_incluye_referencia: bool = False,
                             margen_x: float = 0.01, marcas_y: int = 6) -> None:
    """Dibuja en `ejes` los `puntos` (al menos 2, en orden) contra `referencia` (None: el primer punto). Ya deben
    venir estilizados los ejes (`_estilizar`). El eje X (marcas y etiquetas) lo pone quien llama."""
    xs = [p.momento.timestamp() for p in puntos]
    ys = [float(p.patrimonio_total) for p in puntos]
    base = ys[0] if referencia is None else referencia
    color = Palette.ALZA if ys[-1] >= base else Palette.BAJA
    tramos = tramos_continuos(xs)

    for desde, hasta in tramos:                   # cada tramo por separado: el sombreado no cruza un hueco
        sx, sy = xs[desde:hasta], ys[desde:hasta]
        ejes.fill_between(sx, sy, base, where=[y >= base for y in sy], interpolate=True, color=Palette.ALZA,
                          alpha=0.18, linewidth=0)
        ejes.fill_between(sx, sy, base, where=[y <= base for y in sy], interpolate=True, color=Palette.BAJA,
                          alpha=0.18, linewidth=0)
        ejes.plot(sx, sy, color=color, linewidth=1.5)
    for (_a, fin), _siguiente in zip(tramos, tramos[1:]):       # el hueco: solo une los dos puntos que existen
        ejes.plot([xs[fin - 1], xs[fin]], [ys[fin - 1], ys[fin]], color=Palette.TEXTO, linestyle=":", linewidth=1.2)

    minimo, maximo = min(ys), max(ys)
    if escala_incluye_referencia:
        minimo, maximo = min(minimo, base), max(maximo, base)
    holgura = (maximo - minimo) * 0.08 or max(abs(maximo) * 0.005, 1.0)     # sin variación: un margen mínimo
    inferior, superior = minimo - holgura, maximo + holgura
    ejes.set_ylim(inferior, superior)
    if inferior <= base <= superior:
        ejes.axhline(base, color=Palette.TEXTO, linestyle="--", linewidth=0.8, alpha=0.8)
        if etiqueta_referencia:
            ejes.annotate(etiqueta_referencia, xy=(0.01, base), xycoords=("axes fraction", "data"),
                          xytext=(0, 3), textcoords="offset points", va="bottom", ha="left",
                          fontsize=Palette.TAMANO_TEXTO, color=Palette.TEXTO)
    ejes.annotate(cifra(puntos[-1].patrimonio_total), xy=(1, ys[-1]), xycoords=("axes fraction", "data"),
                  xytext=(3, 0), textcoords="offset points", va="center", fontsize=Palette.TAMANO_TEXTO,
                  color=Palette.FONDO, annotation_clip=False,
                  bbox=dict(boxstyle="square,pad=0.25", fc=color, ec="none"))
    ancho = xs[-1] - xs[0]
    margen = ancho * margen_x if ancho else 1.0
    ejes.set_xlim(xs[0] - margen, xs[-1] + margen)
    ejes.yaxis.set_major_locator(MaxNLocator(nbins=marcas_y))
    ejes.yaxis.set_major_formatter(FuncFormatter(_numero_eje))
