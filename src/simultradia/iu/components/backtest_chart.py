"""Gráfico del resultado de un backtesting para la interfaz: pone la figura de matplotlib dentro de tkinter.

    grafico = BacktestChart(padre)
    grafico.establecer_resultado(resultado)        # lo que entrega BacktestingService
    grafico.establecer_modo("precio")              # "capital" (por omisión) o "precio"
    grafico.resaltar(3)                            # marca con una franja la operación n.º 4 (None = ninguna)

Al pasar el mouse sobre el gráfico, arriba a la izquierda se leen el día y las cifras de esa vela. Cada
actualización redibuja todo: con unos miles de velas es rápido.
"""
from typing import Optional

import ttkbootstrap as ttk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from simultradia.domain.entities.backtest_entity import ResultadoBacktest
from simultradia.iu.components.backtest_render import Dibujo, dibujar_backtest, texto_de_punto
from simultradia.iu.styles import Palette


class BacktestChart(ttk.Frame):
    def __init__(self, parent, alto: int = 360):
        """`alto`: el alto con que arranca (el ancho lo decide el contenedor)."""
        super().__init__(parent)
        self._figura = Figure(facecolor=Palette.FONDO)
        self._lienzo = FigureCanvasTkAgg(self._figura, master=self)
        widget = self._lienzo.get_tk_widget()
        widget.configure(background=Palette.FONDO, highlightthickness=0, width=300, height=alto)
        widget.pack(fill="both", expand=True)

        self._resultado: Optional[ResultadoBacktest] = None
        self._modo = "capital"
        self._resaltada: Optional[int] = None
        self._dibujo: Optional[Dibujo] = None
        self._indice_texto = None
        self._lienzo.mpl_connect("motion_notify_event", self._al_mover)

    def establecer_resultado(self, resultado: Optional[ResultadoBacktest]) -> None:
        self._resultado, self._resaltada = resultado, None
        self._redibujar()

    def establecer_modo(self, modo: str) -> None:
        self._modo = modo
        self._redibujar()

    def resaltar(self, operacion: Optional[int]) -> None:
        self._resaltada = operacion
        self._redibujar()

    def _redibujar(self) -> None:
        self._dibujo = dibujar_backtest(self._figura, self._resultado, self._modo, self._resaltada)
        self._indice_texto = None
        self._lienzo.draw_idle()

    def _al_mover(self, evento) -> None:
        dibujo = self._dibujo
        if dibujo is None or evento.inaxes is not dibujo.ejes or evento.xdata is None:
            return
        indice = min(max(int(round(evento.xdata)), 0), len(dibujo.puntos) - 1)
        if indice != self._indice_texto:
            self._indice_texto = indice
            dibujo.texto.set_text(texto_de_punto(dibujo.puntos[indice], dibujo.modo))
            self._lienzo.draw_idle()
