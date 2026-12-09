"""Gráficos de Inicio, dibujados en una Figure de matplotlib (sin tkinter: se prueba solo).

  - dibujar_patrimonio_24h: solo la línea del patrimonio de las últimas 24 h, sin panel de caída ni selector de rango.
    Usa el dibujo compartido con Portafolio y Replay (`components/equity_line_render`): la referencia es el patrimonio
    de hace 24 h, lo que sube respecto de ella se rellena en verde y lo que baja, en rojo. Si faltan datos (el worker
    estuvo apagado) el tramo se dibuja punteado, sin inventar puntos intermedios.
  - tramos_reparto: convierte el reparto del dinero (saldo y tipos de activo) en los tramos que dibuja el anillo
    compartido (`iu/components/distribution_render.dibujar_distribucion`): el mismo gráfico en Inicio y Portafolio.
"""
from datetime import timedelta
from typing import List, Optional, Sequence

from simultradia.domain.entities.resumen_inicio_entity import GrupoReparto
from simultradia.domain.entities.snapshot_entity import SnapshotPortafolio
from simultradia.iu.components.candle_render import _estilizar        # helper compartido con los demás gráficos
from simultradia.iu.components.equity_line_render import dibujar_linea_patrimonio, patrimonio_al_inicio
from simultradia.iu.components.equity_render import etiquetas_eje_x, marcas_eje_x
from simultradia.iu.formato import dinero, porcentaje
from simultradia.iu.inicio.textos import etiqueta_reparto
from simultradia.iu.styles import Palette

HORAS = 24
_COLORES_TIPO = (Palette.EMA, Palette.SMA, Palette.BOLLINGER, Palette.RSI, Palette.ALZA, Palette.CALMA)


def _vacio(figura, texto: str) -> None:
    figura.text(0.5, 0.5, texto, ha="center", va="center", color=Palette.TEXTO, fontsize=Palette.TAMANO_TEXTO + 2)


def dibujar_patrimonio_24h(figura, puntos: Optional[Sequence[SnapshotPortafolio]],
                           referencia: Optional[float] = None) -> None:
    """`puntos` es la curva entera; se dibujan los de las últimas 24 h. `referencia` es el patrimonio de hace 24 h
    (línea punteada); si falta, se toma de la propia curva (la última foto en o antes de hace 24 h, o su primer punto)."""
    figura.clear()
    figura.set_facecolor(Palette.FONDO)
    vistos = [] if not puntos else [p for p in puntos if p.momento >= puntos[-1].momento - timedelta(hours=HORAS)]
    if len(vistos) < 2:
        _vacio(figura, "Tu curva aparecerá en unos minutos.\nDeja correr el worker.")
        return
    base = patrimonio_al_inicio(puntos, HORAS) if referencia is None else referencia

    ejes = figura.add_subplot(1, 1, 1)
    figura.subplots_adjust(left=0.02, right=0.88, top=0.95, bottom=0.2)
    _estilizar(ejes)
    dibujar_linea_patrimonio(ejes, vistos, base, "Hace 24 h", escala_incluye_referencia=True, margen_x=0.0,
                             marcas_y=4)
    marcas = marcas_eje_x(vistos[0].momento, vistos[-1].momento)
    ejes.set_xticks([m.timestamp() for m in marcas])
    ejes.set_xticklabels(etiquetas_eje_x(marcas))


def colores_reparto(grupos: Sequence[GrupoReparto]) -> List[str]:
    """El color de cada grupo (el mismo en el anillo y en la lista): el saldo en gris, los tipos de activo en color."""
    colores = iter(_COLORES_TIPO)
    return [Palette.TEXTO if g.tipo is None else next(colores, Palette.GRILLA) for g in grupos]


def tramos_reparto(grupos: Sequence[GrupoReparto], moneda: str) -> List[tuple]:
    """Los tramos del anillo compartido: (texto, importe escrito, % escrito, fracción de 0 a 1, color)."""
    return [(etiqueta_reparto(g.tipo, g.posiciones), dinero(g.valor, moneda), porcentaje(g.porcentaje),
             float(g.porcentaje) / 100.0, color) for g, color in zip(grupos, colores_reparto(grupos))]
