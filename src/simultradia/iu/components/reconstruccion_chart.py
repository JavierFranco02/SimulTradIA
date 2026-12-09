"""Gráfico de la curva de una cuenta con lo que le falta o está mal, para Administración · Reconstruir patrimonio.
Pone la figura de matplotlib dentro de tkinter.

    grafico = ReconstruccionChart(padre, alto=320)
    grafico.establecer_analisis(analisis)      # un AnalisisCuenta (None = ninguna cuenta elegida); quita el zoom
    grafico.establecer_analisis(nuevo, conservar_zoom=True)    # mismos datos recalculados: se queda en el tramo elegido
    grafico.establecer_vista("hoy")            # "reconstruccion" (por omisión) o "hoy"
    grafico.establecer_rango("1d")             # "1d", "1s", "1m" o "todo": también cambia cuántos puntos se ven
    grafico.al_cambiar_zoom(accion)            # accion(tramo) cuando se acerca o se vuelve a todo el rango:
                                               # tramo = (desde, hasta) en segundos desde 1970, o None sin zoom
    grafico.quitar_zoom()

Zoom: se arrastra con el botón izquierdo sobre el gráfico para elegir un tramo y se ve solo ese tramo, con la densidad
de puntos que corresponde a su duración. Doble clic (o clic derecho) vuelve a todo el rango. Cambiar de cuenta o de rango también quita el zoom;
cambiar de vista lo conserva (para comparar el mismo tramo).

Al pasar el mouse sobre la curva, arriba a la izquierda se leen la fecha y hora del punto y su patrimonio, saldo y
posiciones (y si el punto es calculado). Cada actualización redibuja todo.
"""
from bisect import bisect_left
from typing import Callable, Optional, Tuple

import ttkbootstrap as ttk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.widgets import SpanSelector

from simultradia.domain.entities.reconstruccion_entity import AnalisisCuenta
from simultradia.iu.components.reconstruccion_render import Dibujo, dibujar_reconstruccion, texto_de_punto
from simultradia.iu.styles import Palette

_TRAMO_MINIMO = 120      # segundos: una selección más corta se toma como un clic y no acerca nada


class ReconstruccionChart(ttk.Frame):
    def __init__(self, parent, alto: int = 320, vista: str = "reconstruccion", rango: str = "1m"):
        """`alto`: el alto con que arranca (el ancho lo decide el contenedor)."""
        super().__init__(parent)
        self._figura = Figure(facecolor=Palette.FONDO)
        self._lienzo = FigureCanvasTkAgg(self._figura, master=self)
        widget = self._lienzo.get_tk_widget()
        widget.configure(background=Palette.FONDO, highlightthickness=0, width=300, height=alto)
        widget.pack(fill="both", expand=True)

        self._analisis: Optional[AnalisisCuenta] = None
        self._vista = vista
        self._rango = rango
        self._zoom: Optional[Tuple[float, float]] = None
        self._al_cambiar_zoom: Optional[Callable[[Optional[Tuple[float, float]]], None]] = None
        self._dibujo: Optional[Dibujo] = None
        self._selector: Optional[SpanSelector] = None
        self._indice_texto = None
        self._lienzo.mpl_connect("motion_notify_event", self._al_mover)
        self._lienzo.mpl_connect("button_press_event", self._al_presionar)

    def establecer_analisis(self, analisis: Optional[AnalisisCuenta], conservar_zoom: bool = False) -> None:
        self._analisis = analisis
        if conservar_zoom and self._zoom is not None:
            self._redibujar()
        else:
            self._poner_zoom(None)

    def establecer_vista(self, vista: str) -> None:
        self._vista = vista
        self._redibujar()

    def establecer_rango(self, rango: str) -> None:
        self._rango = rango
        self._poner_zoom(None)

    def al_cambiar_zoom(self, accion: Callable[[Optional[Tuple[float, float]]], None]) -> None:
        self._al_cambiar_zoom = accion

    def quitar_zoom(self) -> None:
        if self._zoom is not None:
            self._poner_zoom(None)

    def _poner_zoom(self, zoom: Optional[Tuple[float, float]]) -> None:
        """Cambia el tramo que se ve (None = todo el rango), redibuja y avisa."""
        self._zoom = zoom
        self._redibujar()
        if self._al_cambiar_zoom:
            self._al_cambiar_zoom(zoom)

    def _redibujar(self) -> None:
        self._dibujo = dibujar_reconstruccion(self._figura, self._analisis, self._vista, self._rango, self._zoom)
        self._indice_texto = None
        if self._selector is not None:
            self._selector.disconnect_events()      # el anterior quedó pegado a unos ejes que ya no existen
            self._selector = None
        if self._dibujo is not None:
            self._selector = SpanSelector(self._dibujo.ejes, self._al_elegir_tramo, "horizontal", useblit=False,
                                          props=dict(facecolor=Palette.CALMA, alpha=0.25), button=1)
        self._lienzo.draw_idle()

    def _al_elegir_tramo(self, desde: float, hasta: float) -> None:
        if hasta - desde < _TRAMO_MINIMO:
            return
        # Se aplica después de que matplotlib termine de atender el evento: redibujar ahora destruiría los ejes en uso.
        self.after(1, lambda: self._poner_zoom((desde, hasta)))

    def _al_presionar(self, evento) -> None:
        if (evento.dblclick or evento.button == 3) and self._zoom is not None:
            self.after(1, self.quitar_zoom)

    def _al_mover(self, evento) -> None:
        dibujo = self._dibujo
        if dibujo is None or not dibujo.xs or evento.inaxes is not dibujo.ejes or evento.xdata is None:
            return
        xs = dibujo.xs
        i = bisect_left(xs, evento.xdata)
        if i > 0 and (i == len(xs) or evento.xdata - xs[i - 1] <= xs[i] - evento.xdata):
            i -= 1
        i = min(i, len(xs) - 1)
        if i != self._indice_texto:
            self._indice_texto = i
            dibujo.texto.set_text(texto_de_punto(dibujo.puntos[i], dibujo.calculados[i]))
            self._lienzo.draw_idle()
