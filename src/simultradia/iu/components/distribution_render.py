"""Dibuja la distribución del patrimonio en una Figure de matplotlib (sin tkinter: se prueba solo).

Lo usan Portafolio (modo normal) e Inicio (modo resumido), por eso vive en `components/`, como `equity_render.py`.
FigureView (el componente) solo pone esta figura dentro de la interfaz: `FigureView(padre, dibujar_distribucion)`.

  - dibujar_distribucion: un anillo con el total al centro y, al lado, una barra por tramo con su importe y su %.
    Con `resumido=True` (para tarjetas angostas, como la de Inicio) se queda en el anillo y una lista corta con el
    nombre y el % de cada tramo: sin barras ni importes.

Cada barra se mide contra el 100 % del patrimonio (la pista gris es el 100 %), no contra el tramo más grande: una
barra al 35 % ocupa el 35 % de la pista. Los tramos muy pequeños casi no se ven, pero su importe y su % están escritos.

El reparto se calcula en PÍXELES: los nombres, los importes y los % reservan lo que MIDEN sus textos (con la
fuente que haya en el equipo) y la barra se estira con lo que sobra; el total del centro (en dos líneas) se achica hasta caber en el
hueco del anillo. Por eso hay que volver a dibujar si cambia el tamaño. Los importes van fuera de las barras
(no encima) porque un tramo grande taparía su texto.
"""
from typing import Sequence, Tuple

from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath
from matplotlib.transforms import blended_transform_factory

from simultradia.iu.styles import Palette

Tramo = Tuple[str, str, str, float, str]       # (texto, importe escrito, % escrito, fracción de 0 a 1, color)
_MARGEN = 8                  # píxeles
_HUECO_TEXTO = 14            # píxeles de aire entre columnas de texto
_ANCHO_MINIMO_BARRAS = 90    # si con el anillo las barras quedan más angostas, el anillo se omite
_FRACCION_HUECO = 0.512      # diámetro del hueco del anillo respecto del lado de su lienzo (pie: radio 1 de 2,5 y grosor 0,36)
_LADO_MINIMO_RESUMIDO = 80   # en el modo resumido el anillo nunca baja de esto
_PASO_MAXIMO_RESUMIDO = 34   # píxeles entre una fila y la siguiente de la lista del modo resumido


def _ancho_px(texto: str, tamano: float, dpi: float, negrita: bool = False) -> float:
    """Cuánto mide un texto, en píxeles, con la fuente por omisión de matplotlib (la que se usa al dibujarlo)."""
    if not texto:
        return 0.0
    propiedades = FontProperties(weight="bold" if negrita else "normal")
    return TextPath((0, 0), texto, size=tamano, prop=propiedades).get_extents().width * dpi / 72.0


def _dibujar_anillo(figura, tramos: Sequence[Tramo], ancho: float, alto: float, lado: float, dpi: float,
                    titulo_centro: str, valor_centro: str) -> None:
    """El anillo, pegado a la izquierda y centrado en vertical, con el total al centro."""
    anillo = figura.add_axes([_MARGEN / ancho, (alto - lado) / 2 / alto, lado / ancho, lado / alto])
    anillo.pie([max(t[3], 0.0) for t in tramos], colors=[t[4] for t in tramos], startangle=90,
               counterclock=False, wedgeprops=dict(width=0.36, edgecolor=Palette.FONDO, linewidth=1.5))
    anillo.set_aspect("equal")
    hueco = lado * _FRACCION_HUECO
    # El total va en dos líneas (cifra y moneda) y se achica hasta que cabe en el hueco del anillo.
    cifra, _, moneda = valor_centro.rpartition(" ") if " " in valor_centro else (valor_centro, "", "")
    if not cifra:
        cifra, moneda = valor_centro, ""
    tamano_valor = float(Palette.TAMANO_TEXTO)
    while tamano_valor > 5 and _ancho_px(cifra, tamano_valor, dpi, negrita=True) > hueco * 0.8:
        tamano_valor -= 0.5
    anillo.text(0, 0.22, titulo_centro, ha="center", va="center", color=Palette.TEXTO,
                fontsize=max(tamano_valor - 1, 5))
    anillo.text(0, 0.0, cifra, ha="center", va="center", color="white",
                fontsize=tamano_valor, fontweight="bold")
    anillo.text(0, -0.2, moneda, ha="center", va="center", color=Palette.TEXTO,
                fontsize=max(tamano_valor - 1, 5))


def _dibujar_resumido(figura, tramos: Sequence[Tramo], titulo_centro: str, valor_centro: str, ancho: float,
                      alto: float, dpi: float, tamano: float) -> None:
    """Anillo a la izquierda y, a su lado, una fila por tramo: cuadro de color, nombre y %. Sin barras ni importes."""
    ancho_nombres = max(_ancho_px(t[0], tamano, dpi) for t in tramos) * 1.05
    ancho_porcentajes = max(_ancho_px(t[2], tamano, dpi) for t in tramos) * 1.05
    texto_px = 16 + ancho_nombres + _HUECO_TEXTO + ancho_porcentajes
    lado = min(alto * 0.92, max(ancho - 2 * _MARGEN - 16 - texto_px, _LADO_MINIMO_RESUMIDO))
    _dibujar_anillo(figura, tramos, ancho, alto, lado, dpi, titulo_centro, valor_centro)
    izquierda_px = _MARGEN + lado + 16
    derecha_px = ancho - _MARGEN
    paso = min(alto / (len(tramos) + 1), _PASO_MAXIMO_RESUMIDO)
    for i, (texto, _importe, porcentaje, _fraccion, color) in enumerate(tramos):
        y = 0.5 + ((len(tramos) - 1) / 2.0 - i) * paso / alto            # las filas quedan centradas con el anillo
        figura.text(izquierda_px / ancho, y, "■", color=color, fontsize=tamano + 2, ha="left", va="center")
        figura.text((izquierda_px + 16) / ancho, y, texto, color=Palette.TEXTO, fontsize=tamano, ha="left",
                    va="center")
        figura.text(derecha_px / ancho, y, porcentaje, color=Palette.TEXTO, fontsize=tamano, ha="right", va="center")


def dibujar_distribucion(figura, tramos: Sequence[Tramo], titulo_centro: str = "", valor_centro: str = "",
                         resumido: bool = False) -> None:
    figura.clear()
    figura.set_facecolor(Palette.FONDO)
    if not tramos:
        figura.text(0.5, 0.5, "Sin patrimonio todavía.", ha="center", va="center", color=Palette.TEXTO,
                    fontsize=Palette.TAMANO_TEXTO + 2)
        return

    ancho = max(figura.get_figwidth() * figura.dpi, 300.0)
    alto = max(figura.get_figheight() * figura.dpi, 100.0)
    dpi, tamano = figura.dpi, float(Palette.TAMANO_TEXTO)
    if resumido:
        _dibujar_resumido(figura, tramos, titulo_centro, valor_centro, ancho, alto, dpi, tamano)
        return

    # ---- cuánto reserva cada columna de texto (lo que mide su texto más largo)
    def columna(indice: int) -> float:
        return max(_ancho_px(t[indice], tamano, dpi) for t in tramos) * 1.05 + _HUECO_TEXTO

    ancho_nombres, ancho_importe, ancho_porcentaje = columna(0), columna(1), columna(2)
    derecha_px = ancho - _MARGEN - ancho_porcentaje - ancho_importe          # donde terminan las barras
    lado = min(alto * 0.92, ancho * 0.28)
    con_anillo = derecha_px - (_MARGEN + lado + 10 + ancho_nombres) >= _ANCHO_MINIMO_BARRAS
    izquierda_px = _MARGEN + ((lado + 10) if con_anillo else 0) + ancho_nombres

    # ---- anillo, con el total al centro (se omite si no hay ancho)
    if con_anillo:
        _dibujar_anillo(figura, tramos, ancho, alto, lado, dpi, titulo_centro, valor_centro)

    # ---- una barra por tramo (primero arriba), medida contra el 100 %
    n = len(tramos)
    ys = list(range(n))
    barras = figura.add_axes([izquierda_px / ancho, 0.06, max(derecha_px - izquierda_px, 40.0) / ancho, 0.88])
    barras.set_facecolor(Palette.FONDO)
    barras.barh(ys, [100] * n, height=0.46, color=Palette.GRILLA)
    barras.barh(ys, [t[3] * 100 for t in tramos], height=0.46, color=[t[4] for t in tramos])
    barras.set_xlim(0, 100)
    barras.set_ylim(n - 0.5, -0.5)
    barras.set_xticks([])
    barras.set_yticks(ys)
    barras.set_yticklabels([t[0] for t in tramos])
    barras.tick_params(left=False, colors=Palette.TEXTO, labelsize=tamano)
    for borde in barras.spines.values():
        borde.set_visible(False)
    escala = blended_transform_factory(figura.transFigure, barras.transData)    # x: figura; y: la fila
    for y, (_texto, importe, porcentaje, _fraccion, _color) in zip(ys, tramos):
        barras.text(1 - (_MARGEN + ancho_porcentaje) / ancho, y, importe, transform=escala, ha="right",
                    va="center", color=Palette.TEXTO, fontsize=tamano)
        barras.text(1 - _MARGEN / ancho, y, porcentaje, transform=escala, ha="right", va="center",
                    color=Palette.TEXTO, fontsize=tamano)
